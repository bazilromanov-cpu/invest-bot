import telebot
import yfinance as yf
import requests
import json
import matplotlib.pyplot as plt
import mplfinance as mpf
import pandas as pd
import io
from datetime import datetime, timedelta
import time
import threading
import os

# =====================================================
# 1. ТВОЙ ТОКЕН (вставь сюда свой)
# =====================================================
TOKEN = "8844805781:AAHEAhl4XLohFB8umUCmwl1n83u3p5V9ZP8"

bot = telebot.TeleBot(TOKEN)

# =====================================================
# 2. ПОЛУЧЕНИЕ ДАННЫХ
# =====================================================

def get_moex_data(ticker):
    """Получает данные с Московской биржи"""
    try:
        url = f"https://iss.moex.com/iss/engines/stock/markets/shares/boards/tqbr/securities/{ticker}.json"
        response = requests.get(url)
        data = response.json()
        if 'securities' in data:
            info = data['securities']['data'][0]
            columns = data['securities']['columns']
            result = {}
            for i, col in enumerate(columns):
                result[col] = info[i]
            history_url = f"https://iss.moex.com/iss/history/engines/stock/markets/shares/boards/tqbr/securities/{ticker}.json"
            hist_response = requests.get(history_url)
            hist_data = hist_response.json()
            if 'history' in hist_data:
                hist = hist_data['history']['data'][:100]
                return result, hist
        return None, None
    except:
        return None, None

def get_yahoo_data(ticker):
    """Получает данные с Yahoo Finance"""
    try:
        stock = yf.Ticker(ticker)
        info = stock.info
        hist = stock.history(period="1mo")
        return info, hist
    except:
        return None, None

def get_data(ticker):
    """Универсальная функция: пробует MOEX, если нет - Yahoo"""
    if ticker in ['SBER', 'GAZP', 'YNDX', 'VTBR', 'LKOH', 'TATN', 'NVTK', 'PLZL', 'ROSN', 'MGNT']:
        info, hist = get_moex_data(ticker)
        if info:
            return info, hist, 'MOEX'
    info, hist = get_yahoo_data(ticker)
    if info:
        return info, hist, 'Yahoo'
    return None, None, None

# =====================================================
# 3. АНАЛИЗ (ЯДРО ПРОГРАММЫ)
# =====================================================

def analyze_stock(ticker):
    """Главная функция анализа"""
    try:
        info, hist, source = get_data(ticker)
        if not info:
            return {'error': 'Тикер не найден. Проверьте название (например, SBER, AAPL, GAZP)'}
        
        if source == 'Yahoo':
            price = info.get('currentPrice', info.get('regularMarketPrice', 0))
            pe = info.get('trailingPE', 0)
            pb = info.get('priceToBook', 0)
            roe = info.get('returnOnEquity', 0) * 100 if info.get('returnOnEquity') else 0
            debt_equity = info.get('debtToEquity', 0)
            dividend_yield = info.get('dividendYield', 0) * 100 if info.get('dividendYield') else 0
            eps = info.get('trailingEps', 0)
            growth = info.get('earningsGrowth', 0) * 100 if info.get('earningsGrowth') else 0
            market_cap = info.get('marketCap', 0)
        else:
            price = float(info.get('PREVPRICE', 0))
            pe = float(info.get('PE_YIELD', 0))
            pb = float(info.get('P/BV', 0))
            roe = float(info.get('ROE', 0))
            dividend_yield = float(info.get('DIV_YIELD', 0))
            market_cap = float(info.get('CAPITALIZATION', 0))
            debt_equity = 0
            eps = 0
            growth = 0

        pe_score = 100 if pe > 0 and pe < 15 else (50 if pe < 25 else 20) if pe > 0 else 50
        pb_score = 100 if pb > 0 and pb < 1 else (50 if pb < 3 else 20) if pb > 0 else 50
        roe_score = 100 if roe > 20 else (50 if roe > 15 else 20) if roe > 0 else 20
        dividend_score = 100 if dividend_yield > 5 else (50 if dividend_yield > 2 else 20)
        debt_score = 100 if debt_equity < 0.5 else (50 if debt_equity < 1 else 20)
        
        fundamental = (pe_score * 0.20) + (pb_score * 0.15) + (roe_score * 0.20) + (dividend_score * 0.15) + (debt_score * 0.10)
        
        tech_score = 0
        rsi = 50

        if isinstance(hist, list) and len(hist) > 0:
            try:
                closes = [float(row[2]) for row in hist if len(row) > 2]
                if len(closes) > 14:
                    gains = 0
                    losses = 0
                    for i in range(1, min(15, len(closes))):
                        change = closes[-i] - closes[-i-1]
                        if change > 0:
                            gains += change
                        else:
                            losses -= change
                    if losses > 0:
                        rs = gains / losses
                        rsi = 100 - (100 / (1 + rs))
                    else:
                        rsi = 70
                    if rsi < 30:
                        tech_score = 7
                    elif rsi < 45:
                        tech_score = 3
                    elif rsi < 55:
                        tech_score = 0
                    elif rsi < 70:
                        tech_score = -3
                    else:
                        tech_score = -7
            except:
                pass
        elif isinstance(hist, pd.DataFrame) and len(hist) > 0:
            close_prices = hist['Close']
            if len(close_prices) > 14:
                delta = close_prices.diff()
                gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
                loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
                rs = gain / loss
                rsi = 100 - (100 / (1 + rs.iloc[-1])) if len(rs) > 0 else 50
                if rsi < 30:
                    tech_score = 7
                elif rsi < 45:
                    tech_score = 3
                elif rsi < 55:
                    tech_score = 0
                elif rsi < 70:
                    tech_score = -3
                else:
                    tech_score = -7

        tech_normalized = 50 + tech_score * 2
        
        fear_greed = 50
        try:
            url = "https://api.alternative.me/fng/?limit=1"
            response = requests.get(url)
            data = response.json()
            fear_greed = int(data['data'][0]['value'])
        except:
            pass

        total = (fundamental * 0.45) + (tech_normalized * 0.25) + (fear_greed * 0.30)
        
        if total >= 70:
            verdict = "🟢 ПОКУПАТЬ"
            action = "buy"
        elif total >= 50:
            verdict = "🟡 ДЕРЖАТЬ / ЖДАТЬ"
            action = "hold"
        else:
            verdict = "🔴 НЕ ПОКУПАТЬ / ПРОДАВАТЬ"
            action = "sell"

        if price > 0:
            if action == "buy":
                stop_loss = round(price * 0.92, 2)
                take_profit = round(price * 1.25, 2)
            elif action == "hold":
                stop_loss = round(price * 0.85, 2)
                take_profit = round(price * 1.15, 2)
            else:
                stop_loss = round(price * 0.95, 2)
                take_profit = round(price * 1.05, 2)
        else:
            stop_loss = 0
            take_profit = 0

        return {
            'ticker': ticker.upper(),
            'price': round(price, 2),
            'fundamental': round(fundamental, 2),
            'tech': round(tech_normalized, 2),
            'fear_greed': round(fear_greed, 2),
            'total': round(total, 2),
            'verdict': verdict,
            'stop_loss': stop_loss,
            'take_profit': take_profit,
            'pe': round(pe, 2) if pe else 0,
            'roe': round(roe, 2),
            'dividend': round(dividend_yield, 2),
            'rsi': round(rsi, 2),
            'action': action,
            'source': source
        }
    except Exception as e:
        return {'error': f'Ошибка анализа: {str(e)}'}

# =====================================================
# 4. ГРАФИК
# =====================================================

def create_chart(ticker):
    try:
        _, hist, source = get_data(ticker)
        if isinstance(hist, list) and len(hist) > 0:
            dates = []
            prices = []
            for row in hist[:50]:
                try:
                    date = datetime.strptime(row[0], '%Y-%m-%d')
                    price = float(row[2])
                    dates.append(date)
                    prices.append(price)
                except:
                    continue
            if len(prices) > 0:
                plt.figure(figsize=(12, 6))
                plt.plot(dates, prices, color='blue', linewidth=2)
                plt.title(f'{ticker} - Последние 50 дней')
                plt.xlabel('Дата')
                plt.ylabel('Цена')
                plt.grid(True)
                buf = io.BytesIO()
                plt.savefig(buf, format='png')
                buf.seek(0)
                plt.close()
                return buf
        elif isinstance(hist, pd.DataFrame) and len(hist) > 0:
            hist.index = pd.to_datetime(hist.index)
            hist['SMA_20'] = hist['Close'].rolling(window=20).mean()
            hist['SMA_50'] = hist['Close'].rolling(window=50).mean()
            apds = [
                mpf.make_addplot(hist['SMA_20'], color='red', width=1),
                mpf.make_addplot(hist['SMA_50'], color='green', width=1)
            ]
            buf = io.BytesIO()
            mpf.plot(hist, type='candle', addplot=apds, volume=True, style='charles', 
                     title=f'{ticker} - График с объёмами', savefig=buf, returnfig=False)
            buf.seek(0)
            return buf
    except:
        return None
    return None

# =====================================================
# 5. КОМАНДЫ БОТА
# =====================================================

@bot.message_handler(commands=['start', 'help'])
def send_welcome(message):
    bot.reply_to(message, 
        "🤖 *Инвестиционный Архитектор 3.0*\n\n"
        "📊 *Команды:*\n"
        "• Отправь тикер (например, `SBER`, `AAPL`, `GAZP`)\n"
        "• `/chart AAPL` — график акции\n"
        "• `/signal` — все сигналы за сегодня\n"
        "• `/portfolio` — мониторинг портфеля\n\n"
        "🌍 *Поддерживаются:* MOEX 🇷🇺 и NYSE/NASDAQ 🇺🇸",
        parse_mode='Markdown')

@bot.message_handler(commands=['chart'])
def handle_chart(message):
    try:
        ticker = message.text.split(' ')[1].strip().upper()
        bot.send_chat_action(message.chat.id, 'upload_photo')
        chart_buf = create_chart(ticker)
        if chart_buf:
            bot.send_photo(message.chat.id, chart_buf, caption=f"📈 График {ticker}")
        else:
            bot.reply_to(message, "❌ Не удалось построить график")
    except:
        bot.reply_to(message, "❌ Используй: `/chart SBER`")

@bot.message_handler(commands=['signal'])
def handle_signal(message):
    watchlist = ['SBER', 'AAPL', 'GAZP', 'YNDX', 'TSLA', 'LKOH']
    bot.reply_to(message, "⏳ Сканирую рынок...")
    signals = []
    for ticker in watchlist:
        result = analyze_stock(ticker)
        if 'error' not in result:
            signals.append(f"{ticker}: {result['verdict']} ({result['total']}/100)")
    if signals:
        bot.reply_to(message, "📊 *Сигналы на сегодня:*\n\n" + "\n".join(signals), parse_mode='Markdown')
    else:
        bot.reply_to(message, "❌ Нет данных")

@bot.message_handler(commands=['portfolio'])
def handle_portfolio(message):
    bot.reply_to(message, "📁 *Мой портфель*\n\nДобавь свои позиции:\n`/add SBER 100` — 100 акций Сбера", parse_mode='Markdown')

@bot.message_handler(commands=['add'])
def handle_add(message):
    try:
        parts = message.text.split(' ')
        if len(parts) >= 3:
            ticker = parts[1].upper()
            shares = int(parts[2])
            bot.reply_to(message, f"✅ Добавлено: {ticker} ({shares} шт.)")
        else:
            bot.reply_to(message, "❌ Формат: /add SBER 100")
    except:
        bot.reply_to(message, "❌ Ошибка! Используй: /add SBER 100")

@bot.message_handler(func=lambda message: True)
def handle_ticker(message):
    ticker = message.text.strip().upper()
    if ticker.startswith('/'):
        return
    bot.send_chat_action(message.chat.id, 'typing')
    result = analyze_stock(ticker)
    if 'error' in result:
        bot.reply_to(message, f"❌ {result['error']}")
        return
    response = f"""
📊 *ОТЧЁТ ПО {result['ticker']}* ({result['source']})

💰 *Цена:* {result['price']} {'RUB' if result['source'] == 'MOEX' else 'USD'}

📈 *Фундаментал:* {result['fundamental']}/100
📉 *Техника:* {result['tech']}/100
😨 *FEAR & GREED:* {result['fear_greed']}/100

━━━━━━━━━━━━━━━━
🎯 *ИТОГОВЫЙ БАЛЛ:* {result['total']}/100
⚡ *ВЕРДИКТ:* {result['verdict']}
━━━━━━━━━━━━━━━━

📋 *Детали:*
• P/E: {result['pe']}
• ROE: {result['roe']}%
• Дивиденды: {result['dividend']}%
• RSI: {result['rsi']}

🛡️ *Стоп-лосс:* {result['stop_loss']}
🎯 *Тейк-профит:* {result['take_profit']}

💡 *Рекомендация:* {
    '🟢 Покупать на просадках, добавлять в портфель 5-8%' if result['action'] == 'buy' else
    '🟡 Держать, не добавлять, ждать сигнала' if result['action'] == 'hold' else
    '🔴 Не покупать, фиксировать прибыль, снижать долю'
}
    """
    bot.reply_to(message, response, parse_mode='Markdown')
    chart_buf = create_chart(ticker)
    if chart_buf:
        bot.send_photo(message.chat.id, chart_buf, caption=f"📈 График {ticker}")

# =====================================================
# 6. ЗАПУСК
# =====================================================

if __name__ == "__main__":
    print("🤖 Бот запущен! Нажми Ctrl+C для остановки.")
    while True:
        try:
            bot.polling(none_stop=True, interval=0)
        except Exception as e:
            print(f"Ошибка: {e}")
            time.sleep(5)