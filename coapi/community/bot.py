"""Small single-guild bot. Install the optional Discord dependency to run it."""
import asyncio
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import discord
from discord import app_commands
from .activity import snapshot, deliver
from .alerts import Alerts

NONE = discord.AllowedMentions.none()


def main():
    guild_id = int(os.environ["CO_GUILD"])
    repo, repo_id = os.environ["CO_REPOSITORY"], int(os.environ["CO_REPOSITORY_ID"])
    destinations = {k: int(os.environ[v]) for k, v in (("releases", "CO_RELEASE_CHANNEL"),
                    ("github-activity", "CO_ACTIVITY_CHANNEL"))}
    client = discord.Client(intents=discord.Intents(guilds=True), allowed_mentions=NONE)
    tree = app_commands.CommandTree(client)
    target = discord.Object(id=guild_id)
    root = Path.home() / ".coapi-community"
    root.mkdir(exist_ok=True, mode=0o700)
    db = sqlite3.connect(root / "public-feed.sqlite")
    db.execute("CREATE TABLE IF NOT EXISTS sources(id INTEGER PRIMARY KEY,started TEXT)")
    with db:
        db.execute("INSERT OR IGNORE INTO sources VALUES (?,?)",
                   (repo_id, datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")))
    since = db.execute("SELECT started FROM sources WHERE id=?", (repo_id,)).fetchone()[0]

    @tree.command(name="project", description="Find the community source", guild=target)
    async def project(interaction: discord.Interaction):
        if interaction.guild_id != guild_id:
            return
        await interaction.response.defer(ephemeral=True)
        try:
            await asyncio.to_thread(snapshot, repo, repo_id)
        except Exception:
            await interaction.followup.send("Source temporarily unavailable.", ephemeral=True)
            return
        await interaction.followup.send(f"<https://github.com/{repo}>", ephemeral=True)

    alerts_channel = os.getenv("CO_ALERT_CHANNEL")
    alerts_roles = os.getenv("CO_ALERT_ROLES")
    if bool(alerts_channel) != bool(alerts_roles):
        raise ValueError("Configure both alert channel and alert roles")
    if alerts_channel:
        channel_id = int(alerts_channel)
        role_ids = tuple(int(x) for x in alerts_roles.split(","))
        if len(set(role_ids)) != 5 or len(role_ids) != 5 or min(role_ids) <= 0:
            raise ValueError("Five distinct alert roles required")

        @tree.command(name="alerts", description="Manage your notifications", guild=target)
        async def alerts(interaction: discord.Interaction):
            if interaction.guild_id != guild_id:
                return
            if interaction.channel_id != channel_id:
                await interaction.response.send_message(f"Choose notifications in <#{channel_id}>.", ephemeral=True)
                return
            await interaction.response.send_message(
                "**Choose your notifications**\nSelect an alert again to turn it off.",
                view=Alerts(guild_id, channel_id, role_ids), ephemeral=True)

    async def publish(key, body):
        room = client.get_channel(destinations[key])
        if not isinstance(room, discord.TextChannel) or room.guild.id != guild_id:
            raise ValueError("CHANNEL_MISMATCH")
        await room.send(body, allowed_mentions=NONE, suppress_embeds=True)

    async def poll():
        await client.wait_until_ready()
        while not client.is_closed():
            try:
                events = await asyncio.to_thread(snapshot, repo, repo_id)
                await deliver(db, events, repo, repo_id, publish, since)
            except Exception as e:
                print("Delivery deferred", type(e).__name__)
            await asyncio.sleep(360)

    @client.event
    async def setup_hook():
        await tree.sync(guild=target)
        client.activity_task = asyncio.create_task(poll())

    client.run(os.environ["CO_BOT_TOKEN"], log_handler=None)


if __name__ == "__main__":
    main()
