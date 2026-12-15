"""Self-service, zero-permission alert roles for one guild."""
import discord

LABELS = ("Event Notifications", "Server Updates", "Development Updates",
          "Playtest Notifications", "Community Announcements")


class Alerts(discord.ui.View):
    def __init__(self, guild_id, channel_id, role_ids):
        super().__init__(timeout=None)
        if len(set(role_ids)) != len(LABELS) or len(role_ids) != len(LABELS):
            raise ValueError("Five distinct alert roles required")
        for k, (name, role_id) in enumerate(zip(LABELS, role_ids)):
            control = discord.ui.Button(label=name, custom_id=f"co:alerts:v1:{k}",
                                        row=k//3, style=discord.ButtonStyle.secondary)

            async def toggle(i, label=name, target=role_id):
                if i.guild_id != guild_id or i.channel_id != channel_id or i.message.author != i.client.user:
                    return
                await i.response.defer(ephemeral=True)
                role = i.guild.get_role(target)
                if (role is None or role.name != label or role.managed or role.is_default()
                        or role.permissions.value or role >= i.guild.me.top_role
                        or any(role in channel.overwrites for channel in i.guild.channels)):
                    await i.followup.send("Ask staff to check this notification role.", ephemeral=True)
                    return
                member = await i.guild.fetch_member(i.user.id)
                operation = member.remove_roles if role in member.roles else member.add_roles
                await operation(role, reason="Member alert preference")
                current = await i.guild.fetch_member(i.user.id)
                await i.followup.send(label + (" enabled." if role in current.roles else " disabled."), ephemeral=True)

            control.callback = toggle
            self.add_item(control)
