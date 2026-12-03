from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import logging
import os
import re
import shutil
import tempfile
import uuid

import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv
import spotipy
from spotipy.oauth2 import SpotifyClientCredentials
import yt_dlp

from embeds import Colors, error_embed, info_embed, success_embed

load_dotenv()

SPOTIFY_CLIENT_ID = os.getenv("SPOTIFY_CLIENT_ID")
SPOTIFY_CLIENT_SECRET = os.getenv("SPOTIFY_CLIENT_SECRET")


def _resolve_ffmpeg_executable() -> str:
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except (ImportError, RuntimeError):
        return shutil.which("ffmpeg") or "ffmpeg"


FFMPEG_EXECUTABLE = _resolve_ffmpeg_executable()

YTDLP_BASE_OPTIONS = {
    "format": "bestaudio/best",
    "noplaylist": True,
    "quiet": True,
    "no_warnings": True,
    "default_search": "scsearch",
    "source_address": "0.0.0.0",
    "prefer_ffmpeg": True,
    "ffmpeg_location": FFMPEG_EXECUTABLE,
}

SOUNDCLOUD_RE = re.compile(r"https?://(www\.)?soundcloud\.com/\S+")
SPOTIFY_TRACK_RE = re.compile(r"https?://open\.spotify\.com/track/([A-Za-z0-9]+)")
SPOTIFY_PLAYLIST_RE = re.compile(r"https?://open\.spotify\.com/playlist/([A-Za-z0-9]+)")
MAX_PLAYLIST_TRACKS = 25


def _create_spotify_client() -> spotipy.Spotify | None:
    if not SPOTIFY_CLIENT_ID or not SPOTIFY_CLIENT_SECRET:
        return None
    return spotipy.Spotify(
        auth_manager=SpotifyClientCredentials(
            client_id=SPOTIFY_CLIENT_ID,
            client_secret=SPOTIFY_CLIENT_SECRET,
        )
    )


async def _remove_file_safely(path: str | None) -> None:
    if not path:
        return
    for _ in range(5):
        try:
            if os.path.exists(path):
                os.remove(path)
            return
        except PermissionError:
            await asyncio.sleep(0.2)
        except OSError:
            return


async def resolve_query(link: str, spotify: spotipy.Spotify | None) -> list[str]:
    if spotify is None:
        return [link]

    track_match = SPOTIFY_TRACK_RE.match(link)
    if track_match:
        track = await asyncio.to_thread(spotify.track, track_match.group(1))
        return [f"{track['artists'][0]['name']} - {track['name']}"]

    playlist_match = SPOTIFY_PLAYLIST_RE.match(link)
    if playlist_match:
        results = await asyncio.to_thread(spotify.playlist_tracks, playlist_match.group(1))
        queries = [
            f"{item['track']['artists'][0]['name']} - {item['track']['name']}"
            for item in results.get("items", [])
            if item.get("track")
        ]
        return queries[:MAX_PLAYLIST_TRACKS]

    return [link]


async def fetch_metadata(query: str) -> dict | None:
    def extract() -> dict | None:
        with yt_dlp.YoutubeDL(YTDLP_BASE_OPTIONS) as ydl:
            try:
                if SOUNDCLOUD_RE.match(query):
                    return ydl.extract_info(query, download=False)
                info = ydl.extract_info(f"scsearch:{query}", download=False)
                entries = info.get("entries") if info else None
                return entries[0] if entries else None
            except Exception as exc:
                logging.warning("yt-dlp metadata extraction failed for %s: %s", query, exc)
                return None

    return await asyncio.to_thread(extract)


async def download_audio(source_url: str, temp_dir: str) -> str | None:
    def download() -> str | None:
        file_id = uuid.uuid4().hex
        opts = {
            **YTDLP_BASE_OPTIONS,
            "outtmpl": os.path.join(temp_dir, f"{file_id}.%(ext)s"),
        }
        with yt_dlp.YoutubeDL(opts) as ydl:
            try:
                info = ydl.extract_info(source_url, download=True)
                if not info:
                    return None
                if "entries" in info and info["entries"]:
                    info = info["entries"][0]
                downloads = info.get("requested_downloads")
                if downloads and downloads[0].get("filepath"):
                    return downloads[0]["filepath"]
                return ydl.prepare_filename(info)
            except Exception as exc:
                logging.warning("yt-dlp download failed for %s: %s", source_url, exc)
                return None

    return await asyncio.to_thread(download)


class Track:
    def __init__(self, info: dict, requested_by: discord.Member, query: str) -> None:
        self.title: str = info.get("title", "Unknown")
        self.webpage_url: str = info.get("webpage_url") or query
        self.thumbnail: str | None = info.get("thumbnail")
        self.duration: int = info.get("duration", 0)
        self.uploader: str = info.get("uploader", "Unknown")
        self.requested_by: discord.Member = requested_by
        self.file_path: str | None = None

    @property
    def duration_fmt(self) -> str:
        minutes, seconds = divmod(int(self.duration), 60)
        hours, minutes = divmod(minutes, 60)
        return f"{hours}:{minutes:02}:{seconds:02}" if hours else f"{minutes}:{seconds:02}"

    def now_playing_embed(self) -> discord.Embed:
        embed = discord.Embed(
            title="Now Playing",
            description=f"**[{self.title}]({self.webpage_url})**",
            color=Colors.MUSIC,
        )
        embed.add_field(name="Uploader", value=self.uploader, inline=True)
        embed.add_field(name="Duration", value=self.duration_fmt, inline=True)
        embed.add_field(name="Requested by", value=self.requested_by.mention, inline=True)
        if self.thumbnail:
            embed.set_thumbnail(url=self.thumbnail)
        embed.set_footer(
            text=f"Requested by {self.requested_by}",
            icon_url=self.requested_by.display_avatar.url,
        )
        return embed


@dataclass
class GuildMusicState:
    queue: list[Track] = field(default_factory=list)
    current: Track | None = None
    voice_client: discord.VoiceClient | None = None
    loop: bool = False
    volume: float = 0.5
    is_loading: bool = False

    def is_playing(self) -> bool:
        return bool(self.voice_client and self.voice_client.is_playing())

    def is_paused(self) -> bool:
        return bool(self.voice_client and self.voice_client.is_paused())

    def is_active(self) -> bool:
        return self.is_playing() or self.is_paused() or self.is_loading

    def clear(self) -> None:
        self.queue.clear()
        self.current = None
        self.loop = False
        self.is_loading = False


class Music(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.states: dict[int, GuildMusicState] = {}
        self._spotify = _create_spotify_client()
        self._temp_dir = tempfile.mkdtemp(prefix="modmeister_audio_")

    async def cog_unload(self) -> None:
        shutil.rmtree(self._temp_dir, ignore_errors=True)

    def _get_state(self, guild_id: int) -> GuildMusicState:
        return self.states.setdefault(guild_id, GuildMusicState())

    async def _wait_for_dave(self, voice_client: discord.VoiceClient, timeout: float = 5.0) -> None:
        conn = getattr(voice_client, "_connection", None)
        if conn is None or getattr(conn, "dave_protocol_version", 0) == 0:
            return
        deadline = asyncio.get_running_loop().time() + timeout
        while not getattr(conn, "can_encrypt", False):
            if not voice_client.is_connected() or asyncio.get_running_loop().time() >= deadline:
                logging.warning("DAVE session did not become ready; check davey version compatibility.")
                break
            await asyncio.sleep(0.1)

    async def _check_voice(self, interaction: discord.Interaction) -> bool:
        state = self._get_state(interaction.guild_id)
        user_voice = interaction.user.voice

        if not user_voice or not user_voice.channel:
            await interaction.response.send_message(
                embed=error_embed("You need to be in a voice channel to use this command."),
                ephemeral=True,
            )
            return False

        if state.voice_client and user_voice.channel != state.voice_client.channel:
            await interaction.response.send_message(
                embed=error_embed(f"You need to be in {state.voice_client.channel.mention} to control playback."),
                ephemeral=True,
            )
            return False

        return True

    async def _play_next(self, guild_id: int, channel: discord.abc.Messageable) -> None:
        state = self._get_state(guild_id)
        if not state.voice_client or not state.voice_client.is_connected():
            previous = state.current
            state.current = None
            state.is_loading = False
            if previous:
                await _remove_file_safely(previous.file_path)
            return

        if state.loop and state.current:
            next_track = state.current
        else:
            previous = state.current
            if previous:
                await _remove_file_safely(previous.file_path)
                previous.file_path = None

            if state.queue:
                next_track = state.queue.pop(0)
            else:
                state.current = None
                state.is_loading = False
                await channel.send(embed=info_embed("Queue finished", "No more tracks in the queue."))
                return

        state.current = next_track
        state.is_loading = True

        if not next_track.file_path or not os.path.exists(next_track.file_path):
            downloaded_path = await download_audio(next_track.webpage_url, self._temp_dir)
            if not downloaded_path or not os.path.exists(downloaded_path) or os.path.getsize(downloaded_path) == 0:
                await _remove_file_safely(downloaded_path)
                state.current = None
                state.is_loading = False
                await channel.send(embed=error_embed(f"Could not load **{next_track.title}**. Skipping..."))
                await self._play_next(guild_id, channel)
                return
            next_track.file_path = downloaded_path

        await self._wait_for_dave(state.voice_client)

        if not state.voice_client or not state.voice_client.is_connected() or state.current is not next_track:
            state.is_loading = False
            await _remove_file_safely(next_track.file_path)
            return

        try:
            audio = discord.FFmpegPCMAudio(
                next_track.file_path,
                executable=FFMPEG_EXECUTABLE,
                options="-vn",
            )
            source = discord.PCMVolumeTransformer(audio, volume=state.volume)
        except discord.errors.ClientException as exc:
            logging.error("FFmpeg error: %s", exc)
            state.is_loading = False
            await channel.send(embed=error_embed("FFmpeg is not available. Audio playback cannot start."))
            return

        def on_complete(error: Exception | None) -> None:
            if error:
                logging.error("Player error for %s: %s", next_track.title, error)
            asyncio.run_coroutine_threadsafe(self._play_next(guild_id, channel), self.bot.loop)

        state.is_loading = False
        state.voice_client.play(source, after=on_complete)
        await channel.send(embed=next_track.now_playing_embed())

    async def _connect_voice(
        self,
        interaction: discord.Interaction,
        state: GuildMusicState,
    ) -> bool:
        voice_channel = interaction.user.voice.channel
        try:
            if state.voice_client is None or not state.voice_client.is_connected():
                state.voice_client = await asyncio.wait_for(voice_channel.connect(), timeout=10.0)
            elif state.voice_client.channel != voice_channel:
                await state.voice_client.move_to(voice_channel)
        except asyncio.TimeoutError:
            state.voice_client = None
            await interaction.followup.send(embed=error_embed("Timed out trying to connect to voice. Try again."))
            return False
        except Exception as exc:
            state.voice_client = None
            await interaction.followup.send(embed=error_embed(f"Failed to connect to voice: {exc}"))
            return False

        if not state.voice_client.is_connected():
            state.voice_client = None
            await interaction.followup.send(embed=error_embed("Could not connect to voice channel. Try again."))
            return False

        return True

    @app_commands.command(name="play", description="Play a SoundCloud or Spotify track/playlist link")
    @app_commands.guild_only()
    async def play(self, interaction: discord.Interaction, link: str) -> None:
        if not interaction.user.voice or not interaction.user.voice.channel:
            await interaction.response.send_message(
                embed=error_embed("You need to be in a voice channel first."),
                ephemeral=True,
            )
            return

        await interaction.response.defer()
        state = self._get_state(interaction.guild_id)

        if not await self._connect_voice(interaction, state):
            return

        queries = await resolve_query(link, self._spotify)
        if len(queries) > 1:
            await interaction.followup.send(
                embed=info_embed("Spotify Playlist", f"Queuing **{len(queries)}** tracks...")
            )

        queued_tracks: list[Track] = []
        for query in queries:
            info = await fetch_metadata(query)
            if not info:
                continue
            track = Track(info, interaction.user, query)
            state.queue.append(track)
            queued_tracks.append(track)

        if not queued_tracks:
            await interaction.followup.send(embed=error_embed("Could not find or stream the requested track."))
            return

        if not state.is_active():
            if len(queries) == 1:
                try:
                    await interaction.delete_original_response()
                except discord.HTTPException:
                    pass
            await self._play_next(interaction.guild_id, interaction.channel)
            return

        if len(queries) == 1:
            first_track = queued_tracks[0]
            embed = success_embed(
                f"Added **[{first_track.title}]({first_track.webpage_url})** to the queue.",
                thumbnail_url=first_track.thumbnail,
            )
            embed.add_field(name="Position", value=str(len(state.queue)), inline=True)
            embed.add_field(name="Duration", value=first_track.duration_fmt, inline=True)
            await interaction.followup.send(embed=embed)
        else:
            await interaction.followup.send(
                embed=success_embed(f"Added **{len(queued_tracks)}** tracks to the queue.")
            )

    @app_commands.command(name="skip", description="Skip the current track")
    @app_commands.guild_only()
    async def skip(self, interaction: discord.Interaction) -> None:
        if not await self._check_voice(interaction):
            return

        state = self._get_state(interaction.guild_id)
        if not state.is_playing() and not state.is_paused():
            await interaction.response.send_message(
                embed=error_embed("Nothing is playing right now."),
                ephemeral=True,
            )
            return

        skipped_track = state.current
        state.current = None
        state.voice_client.stop()
        if skipped_track:
            self.bot.loop.create_task(_remove_file_safely(skipped_track.file_path))
        await interaction.response.send_message(embed=success_embed("Skipped."))

    @app_commands.command(name="stop", description="Stop playback and clear the queue")
    @app_commands.guild_only()
    async def stop(self, interaction: discord.Interaction) -> None:
        if not await self._check_voice(interaction):
            return

        state = self._get_state(interaction.guild_id)
        if state.voice_client is None:
            await interaction.response.send_message(
                embed=error_embed("I'm not in a voice channel."),
                ephemeral=True,
            )
            return

        current_track = state.current
        voice_client = state.voice_client
        state.clear()
        state.voice_client = None
        await voice_client.disconnect()
        if current_track:
            await _remove_file_safely(current_track.file_path)
        await interaction.response.send_message(embed=success_embed("Stopped and disconnected."))

    @app_commands.command(name="pause", description="Pause the current track")
    @app_commands.guild_only()
    async def pause(self, interaction: discord.Interaction) -> None:
        if not await self._check_voice(interaction):
            return

        state = self._get_state(interaction.guild_id)
        if not state.is_playing():
            await interaction.response.send_message(
                embed=error_embed("Nothing is playing right now."),
                ephemeral=True,
            )
            return

        state.voice_client.pause()
        await interaction.response.send_message(embed=success_embed("Paused."))

    @app_commands.command(name="resume", description="Resume the paused track")
    @app_commands.guild_only()
    async def resume(self, interaction: discord.Interaction) -> None:
        if not await self._check_voice(interaction):
            return

        state = self._get_state(interaction.guild_id)
        if not state.is_paused():
            await interaction.response.send_message(
                embed=error_embed("Nothing is paused right now."),
                ephemeral=True,
            )
            return

        state.voice_client.resume()
        await interaction.response.send_message(embed=success_embed("Resumed."))

    @app_commands.command(name="queue", description="Show the current queue")
    @app_commands.guild_only()
    async def queue(self, interaction: discord.Interaction) -> None:
        state = self._get_state(interaction.guild_id)
        if not state.current and not state.queue:
            await interaction.response.send_message(
                embed=info_embed("Queue", "The queue is empty."),
                ephemeral=True,
            )
            return

        embed = discord.Embed(title="Queue", color=Colors.MUSIC)
        if state.current:
            embed.add_field(
                name="Now Playing",
                value=(
                    f"**[{state.current.title}]({state.current.webpage_url})** "
                    f"`{state.current.duration_fmt}` - {state.current.requested_by.mention}"
                ),
                inline=False,
            )

        if state.queue:
            lines = [
                f"`{idx}.` **[{track.title}]({track.webpage_url})** `{track.duration_fmt}` - {track.requested_by.mention}"
                for idx, track in enumerate(state.queue[:10], start=1)
            ]
            if len(state.queue) > 10:
                lines.append(f"*...and {len(state.queue) - 10} more*")
            embed.add_field(name="Up Next", value="\n".join(lines), inline=False)

        embed.set_footer(text=f"Loop: {'On' if state.loop else 'Off'}")
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="loop", description="Toggle looping the current track")
    @app_commands.guild_only()
    async def loop(self, interaction: discord.Interaction) -> None:
        if not await self._check_voice(interaction):
            return

        state = self._get_state(interaction.guild_id)
        state.loop = not state.loop
        status = "enabled" if state.loop else "disabled"
        await interaction.response.send_message(embed=success_embed(f"Loop {status}."))

    @app_commands.command(name="volume", description="Set playback volume (0-100)")
    @app_commands.guild_only()
    async def volume(self, interaction: discord.Interaction, level: int) -> None:
        if not await self._check_voice(interaction):
            return

        if not 0 <= level <= 100:
            await interaction.response.send_message(
                embed=error_embed("Volume must be between 0 and 100."),
                ephemeral=True,
            )
            return

        state = self._get_state(interaction.guild_id)
        if not state.is_playing() and not state.is_paused():
            await interaction.response.send_message(
                embed=error_embed("Nothing is playing right now."),
                ephemeral=True,
            )
            return

        state.volume = level / 100
        if isinstance(state.voice_client.source, discord.PCMVolumeTransformer):
            state.voice_client.source.volume = state.volume

        await interaction.response.send_message(embed=success_embed(f"Volume set to **{level}%**."))

    @app_commands.command(name="nowplaying", description="Show the currently playing track")
    @app_commands.guild_only()
    async def nowplaying(self, interaction: discord.Interaction) -> None:
        state = self._get_state(interaction.guild_id)
        if not state.current:
            await interaction.response.send_message(
                embed=info_embed("Nothing playing", "No track is currently playing."),
                ephemeral=True,
            )
            return

        await interaction.response.send_message(embed=state.current.now_playing_embed())


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Music(bot))