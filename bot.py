import os
import getpass
import logging
import discord
from discord import app_commands
from discord.ext import commands

GUILD_ID = 1582382797702828126
ROLE_IDS = {1: 1584245914493526106, 2: 1588046111732400218, 3: 1588377242075922452}
logging.basicConfig(level=logging.INFO)
intents = discord.Intents.default()
intents.members = True
bot = commands.Bot(command_prefix='!', intents=intents)
guild_object = discord.Object(id=GUILD_ID)

async def update_booster(member):
    if member.bot:
        return
    roles = [member.guild.get_role(role_id) for role_id in ROLE_IDS.values()]
    if any(role is None for role in roles):
        logging.error('A booster role is missing; check role IDs and server.')
        return
    existing = [role for role in roles if role in member.roles]
    if member.premium_since is None:
        if existing:
            await member.remove_roles(*existing, reason='Member stopped boosting')
    elif not existing:
        await member.add_roles(roles[0], reason='Member started boosting')

@bot.event
async def on_ready():
    guild = bot.get_guild(GUILD_ID)
    if guild is None:
        logging.error('Bot is not in the configured server.')
        return
    await bot.tree.sync(guild=guild_object)
    logging.info('Online as %s. Checking members; this can take time.', bot.user)
    try:
        async for member in guild.fetch_members(limit=None):
            try:
                await update_booster(member)
            except discord.HTTPException:
                logging.exception('Could not update member %s', member.id)
    except discord.HTTPException:
        logging.exception('Could not fetch members. Check Server Members Intent and permissions.')
    logging.info('Initial check complete.')

BOOST_NOTIFICATIONS_CHANNEL_ID = 1583848906222211092

@bot.event
async def on_member_update(before, after):
    if after.guild.id != GUILD_ID or after.bot:
        return
    was_boosting = before.premium_since is not None
    is_boosting = after.premium_since is not None
    if was_boosting == is_boosting:
        return
    channel = after.guild.get_channel(BOOST_NOTIFICATIONS_CHANNEL_ID)
    if channel is None:
        logging.error('Boost notification channel not found: %s', BOOST_NOTIFICATIONS_CHANNEL_ID)
    else:
        title = 'Server Boost Started' if is_boosting else 'Server Boost Ended'
        detail = 'started boosting the server.' if is_boosting else 'stopped boosting the server entirely.'
        embed = discord.Embed(title=title, description=f'{after.mention} {detail}', color=0x57F287 if is_boosting else 0xED4245)
        embed.set_footer(text=f'Member ID: {after.id}')
        try:
            await channel.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())
        except discord.HTTPException:
            logging.exception('Could not send boost notification for member %s', after.id)
    try:
        await update_booster(after)
    except discord.HTTPException:
        logging.exception('Could not update member %s', after.id)

MODERATOR_ROLE_IDS = {1583845245680881674, 1588045826628919418, 1588045787974336574, 1588045887853301770, 1582385783183249468, 1582385769887174767, 1582385773297143838, 1588045957914959994, 1582385778778968167, 1582385765298733097, 1583845444646080574}

def moderator_or_above(interaction: discord.Interaction):
    member = interaction.user
    return isinstance(member, discord.Member) and (member.guild_permissions.administrator or member.id == member.guild.owner_id or any(role.id in MODERATOR_ROLE_IDS for role in member.roles))

def trial_moderator_or_above(interaction: discord.Interaction):
    member = interaction.user
    return moderator_or_above(interaction) or (isinstance(member, discord.Member) and any(role.id == 1588046007508140113 for role in member.roles))

def tester_or_above(interaction: discord.Interaction):
    member = interaction.user
    return moderator_or_above(interaction) or (isinstance(member, discord.Member) and any(role.id in {1586905621750354031, 1588046007508140113} for role in member.roles))

@bot.tree.error
async def command_error(interaction, error):
    if not interaction.response.is_done():
        if isinstance(error, app_commands.CheckFailure):
            await interaction.response.send_message('You do not have permission to use this command.', ephemeral=True)
        else:
            logging.error('Application command failed: %s', error)
            await interaction.response.send_message('The command could not be completed.', ephemeral=True)

@bot.tree.command(name='booster-tier', description='Set a verified booster tier', guild=guild_object)
@app_commands.describe(member='The member whose boosts were verified', tier='Verified tier: 1, 2, or 3')
@app_commands.choices(tier=[app_commands.Choice(name='Tier 1', value=1), app_commands.Choice(name='Tier 2', value=2), app_commands.Choice(name='Tier 3', value=3)])
@app_commands.check(moderator_or_above)
async def booster_tier(interaction: discord.Interaction, member: discord.Member, tier: app_commands.Choice[int]):
    if member.premium_since is None:
        await interaction.response.send_message('This member is not currently boosting the server.', ephemeral=True)
        return
    roles = [interaction.guild.get_role(role_id) for role_id in ROLE_IDS.values()]
    if any(role is None for role in roles):
        await interaction.response.send_message('A configured booster role is missing.', ephemeral=True)
        return
    chosen = roles[tier.value - 1]
    try:
        await member.add_roles(chosen, reason=f'Booster tier set by {interaction.user}')
        others = [role for role in roles if role != chosen and role in member.roles]
        if others:
            await member.remove_roles(*others, reason=f'Booster tier set by {interaction.user}')
        await interaction.response.send_message(f'Set {member.mention} to Tier {tier.value}. Staff must verify the boost count.', ephemeral=True)
    except discord.HTTPException:
        logging.exception('Failed to set booster tier')
        if not interaction.response.is_done():
            await interaction.response.send_message('Could not update roles. Check Manage Roles and role order.', ephemeral=True)

@booster_tier.error
async def booster_tier_error(interaction, error):
    if not interaction.response.is_done():
        await interaction.response.send_message('Only Moderators and higher staff can use this command.', ephemeral=True)

class LOAForm(discord.ui.Modal, title='LOA Request'):
    roblox_username = discord.ui.TextInput(label='Roblox Username', max_length=100)
    discord_username = discord.ui.TextInput(label='Discord Username', max_length=100)
    request_date = discord.ui.TextInput(label='Date requested', placeholder='For example: 1 January 2027', max_length=100)
    duration = discord.ui.TextInput(label='Time requested for LOA', placeholder='For example: 1 week', max_length=100)
    reason = discord.ui.TextInput(label='Reason', style=discord.TextStyle.paragraph, max_length=1000)

    async def on_submit(self, interaction: discord.Interaction):
        embed = discord.Embed(title='LOA Request', color=0x5865F2)
        for name, value in [('Roblox Username', self.roblox_username), ('Discord Username', self.discord_username), ('Date', self.request_date), ('Time', self.duration), ('Reason', self.reason)]:
            embed.add_field(name=name, value=str(value), inline=False)
        embed.set_footer(text=f'Submitted by {interaction.user}')
        await interaction.response.send_message('Sending your LOA request...', ephemeral=True)
        try:
            await interaction.channel.send(content='<@&1582385765298733097> <@&1583845444646080574>', embed=embed, allowed_mentions=discord.AllowedMentions(roles=[discord.Object(id=1582385765298733097), discord.Object(id=1583845444646080574)], users=False, everyone=False))
            await interaction.edit_original_response(content='Your LOA request was submitted in this channel.')
        except discord.HTTPException:
            await interaction.edit_original_response(content='Could not send the request. Check that the bot can send messages and embed links in this channel.')

class EvidenceForm(discord.ui.Modal, title='Evidence Submission'):
    username = discord.ui.TextInput(label='Username', max_length=100)
    reason = discord.ui.TextInput(label='Ban reason', max_length=300)
    duration = discord.ui.TextInput(label='Duration', max_length=100)
    proof = discord.ui.TextInput(label='Proof', placeholder='Paste a video link or other proof details', style=discord.TextStyle.paragraph, max_length=1000)

    async def on_submit(self, interaction: discord.Interaction):
        embed = discord.Embed(title='Evidence Submission', color=0xED4245)
        for name, value in [('Username', self.username), ('Ban reason', self.reason), ('Duration', self.duration), ('Proof', self.proof)]:
            embed.add_field(name=name, value=str(value), inline=False)
        embed.set_footer(text=f'Submitted by {interaction.user}')
        await interaction.response.send_message('Sending your evidence submission...', ephemeral=True)
        try:
            await interaction.channel.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())
            await interaction.edit_original_response(content='Your evidence submission was posted in this channel.')
        except discord.HTTPException:
            await interaction.edit_original_response(content='Could not send the evidence. Check that the bot can send messages and embed links in this channel.')

@bot.tree.command(name='loa', description='Submit a leave of absence request', guild=guild_object)
@app_commands.check(tester_or_above)
async def loa(interaction: discord.Interaction):
    await interaction.response.send_modal(LOAForm())

@bot.tree.command(name='evidence', description='Submit evidence for a ban', guild=guild_object)
@app_commands.check(trial_moderator_or_above)
async def evidence(interaction: discord.Interaction):
    await interaction.response.send_modal(EvidenceForm())

@bot.tree.command(name='message', description='Send a message as the bot in this channel', guild=guild_object)
@app_commands.describe(text='The message for the bot to send')
@app_commands.check(lambda interaction: interaction.user.id == 1426312850116182206)
async def message(interaction: discord.Interaction, text: app_commands.Range[str, 1, 2000]):
    if not text.strip():
        await interaction.response.send_message('Please enter a message.', ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        await interaction.channel.send(text, allowed_mentions=discord.AllowedMentions.none())
        await interaction.followup.send('Message sent.', ephemeral=True)
    except discord.HTTPException:
        logging.exception('Could not send message')
        await interaction.followup.send('Could not send the message. Check the bot’s channel permissions.', ephemeral=True)

@bot.tree.command(name='ping', description='Check whether the bot is online', guild=guild_object)
async def ping(interaction: discord.Interaction):
    await interaction.response.send_message(f'Pong! Bot connection latency: {round(bot.latency * 1000)} ms.')

if __name__ == '__main__':
    token = os.environ.get('DISCORD_BOT_TOKEN')
    if not token:
        import tkinter as tk
        from tkinter import simpledialog
        root = tk.Tk()
        root.withdraw()
        root.attributes('-topmost', True)
        token = simpledialog.askstring('Booster bot', 'Paste your Discord bot token:', show='*', parent=root)
        root.destroy()
    token = (token or '').strip()
    if not token:
        raise SystemExit('No bot token supplied.')
    bot.run(token, log_handler=None)












