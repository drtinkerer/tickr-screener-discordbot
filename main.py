import discord
from discord.ext import commands
import logging
from dotenv import load_dotenv
import os
import re
from pyfinviz.quote import Quote
from datetime import datetime

load_dotenv()
token = os.getenv('DISCORD_TOKEN')

# Configure logging to console for container compatibility
handler = logging.StreamHandler()
handler.setFormatter(logging.Formatter('%(asctime)s:%(levelname)s:%(name)s: %(message)s'))

intents = discord.Intents.default()
intents.message_content = True

bot = commands.Bot(command_prefix='!', intents=intents)


def extract_quote(ticker):
    """Extract stock quote data from finviz"""
    quote = Quote(ticker=ticker)
    df = quote.fundamental_df

    # Process volume to convert to millions
    volume_raw = df['Volume'].iloc[0] if 'Volume' in df.columns else None
    volume_formatted = None
    if volume_raw:
        # Remove commas and convert to number
        volume_num = float(volume_raw.replace(',', ''))
        # Convert to millions and format
        volume_formatted = f"{volume_num / 1_000_000:.2f}M"

    # Process IPO date and calculate time since IPO
    ipo_date = df['IPO'].iloc[0] if 'IPO' in df.columns else None
    ipo_since = None
    if ipo_date and ipo_date != '-':
        try:
            # Parse IPO date (format varies, could be "Dec 12, 1980" or similar)
            ipo_dt = datetime.strptime(ipo_date, "%b %d, %Y")
            days_diff = (datetime.now() - ipo_dt).days

            # Show in days if < 252 trading days (~1 year), otherwise in years
            if days_diff < 252:
                ipo_since = f"{days_diff} days"
            else:
                years_diff = days_diff / 365.25  # Account for leap years
                ipo_since = f"{years_diff:.1f} years"
        except:
            ipo_since = "N/A"

    return {
        'ticker': ticker,
        'insider_own': df['Insider Own'].iloc[0] if 'Insider Own' in df.columns else None,
        'market_cap': df['Market Cap'].iloc[0] if 'Market Cap' in df.columns else None,
        'shs_float': df['Shs Float'].iloc[0] if 'Shs Float' in df.columns else None,
        'inst_own': df['Inst Own'].iloc[0] if 'Inst Own' in df.columns else None,
        'short_float': df['Short Float'].iloc[0] if 'Short Float' in df.columns else None,
        'short_ratio': df['Short Ratio'].iloc[0] if 'Short Ratio' in df.columns else None,
        'sma200': df['SMA200'].iloc[0] if 'SMA200' in df.columns else None,
        'price': df['Price'].iloc[0] if 'Price' in df.columns else None,
        'volume': volume_formatted,
        'change': df['Change'].iloc[0] if 'Change' in df.columns else None,
        'country': quote.sectors[-1] if quote.sectors else None,
        'industry': quote.sectors[1] if len(quote.sectors) > 1 else None,
        'ipo_date': ipo_date if ipo_date != '-' else 'N/A',
        'ipo_since': ipo_since if ipo_since else 'N/A',
    }


def create_discord_embed(data):
    """
    Create Discord embed for stock alerts

    Args:
        data: Stock data dictionary from extract_quote()

    Returns:
        discord.Embed object
    """
    # Determine color based on price change
    change_str = data.get('change', '0%')
    is_positive = '+' in change_str or (not '-' in change_str and float(change_str.replace('%', '')) > 0)
    color = discord.Color.green() if is_positive else discord.Color.red()

    # Add emoji based on change
    trend_emoji = "📈" if is_positive else "📉"

    # Create embed with title and description
    embed = discord.Embed(
        title=f"{trend_emoji} **${data['ticker']}**",
        description=f"**{data['industry']}** • {data['country']}",
        color=color
    )

    # Price Overview Section (prominent)
    embed.add_field(
        name="💰 Price",
        value=f"```\n${data['price']}\n```",
        inline=True
    )
    embed.add_field(
        name="📊 Change",
        value=f"```diff\n{data['change']}\n```",
        inline=True
    )
    embed.add_field(
        name="💎 Market Cap",
        value=f"```\n{data['market_cap']}\n```",
        inline=True
    )

    # Trading Metrics
    embed.add_field(
        name="",
        value="**📈 Trading Metrics**",
        inline=False
    )
    embed.add_field(name="Volume", value=f"`{data['volume']}`", inline=True)
    embed.add_field(name="SMA 200", value=f"`{data['sma200']}`", inline=True)
    embed.add_field(name="Float", value=f"`{data['shs_float']}`", inline=True)

    # Ownership Data
    embed.add_field(
        name="",
        value="**👥 Ownership**",
        inline=False
    )
    embed.add_field(name="Insider Own", value=f"`{data['insider_own']}`", inline=True)
    embed.add_field(name="Institutional", value=f"`{data['inst_own']}`", inline=True)
    embed.add_field(name="IPO Since", value=f"`{data['ipo_since']}`", inline=True)

    # Short Interest
    embed.add_field(
        name="",
        value="**🔻 Short Interest**",
        inline=False
    )
    embed.add_field(name="Short Float", value=f"`{data['short_float']}`", inline=True)
    embed.add_field(name="Short Ratio", value=f"`{data['short_ratio']}`", inline=True)
    embed.add_field(name="‎", value="‎", inline=True)  # Spacer for alignment

    # Footer with absolute timestamp
    current_time = datetime.now().strftime("%Y-%m-%d %H:%M")
    embed.set_footer(
        text=f"Data from Finviz • {current_time}",
        icon_url="https://finviz.com/favicon.ico"
    )

    # Add quick action links in description
    links_text = f"\n\n[View on Finviz](https://finviz.com/quote.ashx?t={data['ticker']}) • [Yahoo Finance](https://finance.yahoo.com/quote/{data['ticker']})"
    embed.description += links_text

    return embed


@bot.event
async def on_ready():
    print(f"⚡️ {bot.user.name} is ready!")


@bot.event
async def on_message(message):
    # Ignore bot's own messages
    if message.author == bot.user:
        return

    # Check for ticker pattern: !TICKER
    ticker_pattern = re.compile(r"^!([A-Z]{1,5})$", re.IGNORECASE)
    match = ticker_pattern.match(message.content)

    if match:
        ticker = match.group(1).upper()
        try:
            # Fetch and send stock data as a reply
            data = extract_quote(ticker)
            embed = create_discord_embed(data)
            await message.reply(embed=embed)

        except Exception as e:
            await message.reply(f"Sorry, couldn't fetch data for !{ticker}. Error: {str(e)}")

    # Process commands
    await bot.process_commands(message)


@bot.command()
async def reply(ctx):
    await ctx.reply("This is a reply to your message!")


bot.run(token, log_handler=handler, log_level=logging.DEBUG)