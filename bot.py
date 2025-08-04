import os
import discord
import gspread
from oauth2client.service_account import ServiceAccountCredentials
import re
from datetime import datetime
from flask import Flask
from threading import Thread
import time  ### 오뚝이 기능을 위한 추가

# --- 웹서버 설정 (봇을 깨어있게 함) ---
app = Flask('')


@app.route('/')
def home():
    return "The bot is alive!"


def run_flask():
    app.run(host='0.0.0.0', port=8080)


def keep_alive():
    t = Thread(target=run_flask)
    t.start()


# --- 웹서버 설정 끝 ---

# --- 여기에 내 정보를 입력하세요! ---
DISCORD_BOT_TOKEN = os.environ['DISCORD_BOT_TOKEN']
TARGET_CHANNEL_ID = 1397097250802372643
GOOGLE_SHEET_NAME = '통계'
# --- 설정 끝 ---

# --- 이 아래는 수정할 필요 없습니다 ---
GOOGLE_JSON_KEYFILE = 'credentials.json'
scope = [
    'https://spreadsheets.google.com/feeds',
    'https://www.googleapis.com/auth/drive'
]
creds = ServiceAccountCredentials.from_json_keyfile_name(
    GOOGLE_JSON_KEYFILE, scope)
client = gspread.authorize(creds)
sheet = client.open(GOOGLE_SHEET_NAME).sheet1
pending_tasks = {}
intents = discord.Intents.default()
intents.messages = True
intents.message_content = True
bot = discord.Client(intents=intents)

log_pattern = re.compile(r"\[(\d{4}-\d{2}-\d{2}\s\d{2}:\d{2}:\d{2})\]\s"
                         r"(.+?)"
                         r"__"
                         r"(시작|종료:\s*(.*))")


@bot.event
async def on_ready():
    print(f'{bot.user}으로 로그인 성공!')
    print('봇이 준비되었습니다. 메시지를 감시합니다...')


@bot.event
async def on_message(message):
    if message.channel.id != TARGET_CHANNEL_ID or not message.author.bot:
        return
    match = log_pattern.match(message.content)
    if not match: return
    timestamp_str, full_id_block, status_full = match.group(1), match.group(
        2), match.group(3)
    try:
        file_name, guid = full_id_block.rsplit('_', 1)
    except ValueError:
        print(f"경고: GUID를 찾을 수 없는 로그 형식입니다: {message.content}")
        return
    task_key = full_id_block
    timestamp_dt = datetime.strptime(timestamp_str, '%Y-%m-%d %H:%M:%S')
    if status_full == '시작':
        print(f"[{task_key}] 시작 메시지 감지됨. 새로운 행을 생성합니다.")
        row_to_add_start = [guid, file_name, timestamp_str]
        try:
            sheet.append_row(row_to_add_start,
                             value_input_option='USER_ENTERED')
            print(f"[{task_key}] 시작 데이터를 기록했습니다.")
            pending_tasks[task_key] = {'start_time_dt': timestamp_dt}
        except Exception as e:
            print(f"시작 데이터 기록 중 구글 시트 오류 발생: {e}")
    elif status_full.startswith('종료:'):
        print(f"[{task_key}] 종료 메시지 감지됨. GUID로 가장 최근 행을 찾아 업데이트합니다.")
        if task_key in pending_tasks:
            start_info = pending_tasks.pop(task_key)
            start_time = start_info['start_time_dt']
            try:
                found_cells = sheet.findall(guid)
                target_row = None
                if not found_cells:
                    print(f"경고: 시트에서 GUID '{guid}'를 찾을 수 없습니다. 업데이트를 건너뜁니다.")
                    pending_tasks[task_key] = start_info
                    return
                for cell in reversed(found_cells):
                    end_time_cell_value = sheet.cell(cell.row, 4).value
                    if end_time_cell_value is None or end_time_cell_value == '':
                        target_row = cell.row
                        break
                if target_row is None:
                    print(
                        f"경고: GUID '{guid}'에 대한 모든 행이 이미 완료되었습니다. 업데이트할 대상이 없습니다."
                    )
                    return
                print(
                    f"GUID '{guid}'에 대한 미완료 행을 {target_row}번째 행에서 찾았습니다. 업데이트를 진행합니다."
                )
                duration = round((timestamp_dt - start_time).total_seconds(),
                                 2)
                result_str = status_full.split(':')[1].strip()
                attempts, success = (result_str.split('-') if '-' in result_str
                                     else ('N/A', result_str))
                cells_to_update = [
                    gspread.Cell(row=target_row, col=4, value=timestamp_str),
                    gspread.Cell(row=target_row, col=5, value=duration),
                    gspread.Cell(row=target_row, col=6, value=attempts),
                    gspread.Cell(row=target_row, col=7, value=success)
                ]
                sheet.update_cells(cells_to_update)
                print(
                    f"[{task_key}] {target_row}번째 행의 종료 데이터를 성공적으로 업데이트했습니다.")
            except Exception as e:
                print(f"종료 데이터 업데이트 중 구글 시트 오류 발생: {e}")
                pending_tasks[task_key] = start_info
        else:
            print(f"경고: [{task_key}]에 대한 시작 시간을 찾을 수 없습니다.")


# --- '오뚝이' 로직 시작 --- ###
while True:
    try:
        keep_alive()  # 웹서버 켜기
        bot.run(DISCORD_BOT_TOKEN)  # 봇 실행
    except Exception as e:
        print("!!!!!!!!!!!!!! 봇 실행 중 심각한 오류 발생 !!!!!!!!!!!!!!")
        print(e)
        print("5초 후 봇을 재시작합니다...")
        time.sleep(5)  # 5초 대기
# --- '오뚝이' 로직 끝 --- ###
