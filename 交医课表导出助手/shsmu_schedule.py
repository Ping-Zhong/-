# -*- coding: utf-8 -*-
"""
Created on Mon Mar  2 11:48:14 2026

@author: peter
"""

import requests
import json
import webbrowser
import threading
import re
from flask import Flask, render_template_string, request, Response
from datetime import datetime

app = Flask(__name__)

# 默认 Cookie 模板，保持交医 WebVPN 的心跳字段
COOKIE_TEMPLATE = "wengine_vpn_ticketwebvpn2_shsmu_edu_cn={ticket}; show_vpn=0; heartbeat=1; show_faq=0; refresh=0"

HTML_PAGE = """
<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <title>SHSMU 课表一键导出 (通用适配版)</title>
    <style>
        body { font-family: -apple-system, sans-serif; max-width: 550px; margin: 40px auto; padding: 20px; background: #f4f7f9; }
        .card { background: white; padding: 30px; border-radius: 12px; box-shadow: 0 4px 20px rgba(0,0,0,0.08); }
        h2 { color: #0056b3; text-align: center; margin-bottom: 20px; }
        .input-group { margin-bottom: 15px; }
        label { display: block; margin-bottom: 5px; font-weight: bold; color: #444; font-size: 14px; }
        input { width: 100%; padding: 10px; border: 1px solid #ddd; border-radius: 8px; box-sizing: border-box; font-size: 13px; }
        button { background: #007bff; color: white; border: none; padding: 14px; width: 100%; border-radius: 8px; cursor: pointer; font-size: 16px; font-weight: bold; margin-top: 10px; }
        .note { font-size: 12px; color: #666; background: #e7f3ff; border: 1px solid #91d5ff; padding: 12px; border-radius: 6px; margin-top: 15px; }
        code { color: #c41d7f; background: #f5f5f5; padding: 2px 4px; border-radius: 4px; }
    </style>
</head>
<body>
    <div class="card">
        <h2>📅 交医课表一键导出</h2>
        <form method="post">
            <div class="input-group">
                <label>1. 粘贴登录后的任意网址 (URL):</label>
                <input type="text" name="current_url" placeholder="示例: https://webvpn2.shsmu.edu.cn/https/777264.../Home" required>
            </div>
            <div class="input-group">
                <label>2. 输入 Ticket (Value):</label>
                <input type="text" name="ticket" placeholder="粘贴 wengine_vpn_ticket 的值" required>
            </div>
            <div style="display: flex; gap: 15px;">
                <div style="flex: 1;">
                    <label>开始日期：</label>
                    <input type="date" name="start" value="2026-03-02">
                </div>
                <div style="flex: 1;">
                    <label>结束日期：</label>
                    <input type="date" name="end" value="2026-03-08">
                </div>
            </div>
            <button type="submit">生成并下载 .ics 文件</button>
        </form>
        <div class="note">
            <strong>💡 如何获取：</strong><br>
            - <b>URL</b>: 登录 WebVPN 进入教务系统后，直接复制地址栏里的全部内容。<br>
            - <b>Ticket</b>: 按 F12 在 <code>Application</code> -> <code>Cookies</code> 中查找。
        </div>
    </div>
</body>
</html>
"""

def generate_ics(events):
    dtstamp = datetime.now().strftime("%Y%m%dT%H%M%S")
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//SHSMU//EN", 
        "CALSCALE:GREGORIAN", "METHOD:PUBLISH", "X-WR-TIMEZONE:Asia/Shanghai"
    ]
    for e in events:
        start = e.get("Start", "").replace("-", "").replace(":", "")
        end = e.get("End", "").replace("-", "").replace(":", "")
        if not start: continue
        lines.extend([
            "BEGIN:VEVENT",
            f"DTSTART;TZID=Asia/Shanghai:{start}",
            f"DTEND;TZID=Asia/Shanghai:{end}",
            f"SUMMARY:{e.get('Curriculum', '课程')}",
            f"LOCATION:{e.get('ClassroomAcademy', e.get('Classroom', ''))}",
            f"DESCRIPTION:教师:{e.get('TeacherName','')}\\n代码:{e.get('CourseCode','')}\\n备注:{e.get('Title','')}",
            f"UID:{e.get('ID','idx')}-{start}@shsmu.edu.cn",
            f"DTSTAMP:{dtstamp}",
            "END:VEVENT"
        ])
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines)

@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "POST":
        user_url = request.form["current_url"].strip()
        ticket = request.form["ticket"].strip()
        start = request.form["start"]
        end = request.form["end"]

        # --- 增强型正则解析 ---
        # 寻找包含 /https/ 和随后的哈希字符的部分
        # 匹配结果 example: https://webvpn2.shsmu.edu.cn/https/77726476...9aac
        match = re.search(r'(https://webvpn2\.shsmu\.edu\.cn/https/[a-z0-9!]+)', user_url)
        
        if not match:
            return "<h3>❌ URL 识别失败</h3><p>请确保粘贴的是包含 <code>webvpn2.shsmu.edu.cn/https/...</code> 的完整网址。</p>"
        
        base_path = match.group(1)
        api_url = f"{base_path}/Home/GetCurriculumTable?vpn-12-o2-jwstu.shsmu.edu.cn&Start={start}&End={end}"
        full_cookie = COOKIE_TEMPLATE.format(ticket=ticket)

        headers = {
            "Accept": "application/json, text/javascript, */*; q=0.01",
            "Cookie": full_cookie,
            "Referer": f"{base_path}/Home/Timetable",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/145.0.0.0 Safari/537.36",
            "X-Requested-With": "XMLHttpRequest"
        }

        try:
            resp = requests.get(api_url, headers=headers, timeout=15)
            # 无论响应头如何，尝试按 JSON 处理
            try:
                data = resp.json()
            except:
                data = json.loads(resp.text)

            course_list = data.get("List", [])
            if not course_list:
                # 即使返回 success: true, 列表也可能为空
                title = data.get('Title', '未知会话')
                return f"<h3>⚠️ 获取成功但列表为空</h3><p>后端消息: {title}</p><p>可能原因：该日期范围内没有排课，或者 VPN 哈希已失效。</p>"

            ics = generate_ics(course_list)
            return Response(ics, mimetype="text/calendar", headers={"Content-Disposition": "attachment; filename=SHSMU_Schedule.ics"})

        except Exception as e:
            return f"<h3>❌ 抓取失败</h3><p>报错信息: {str(e)}</p><p>请检查网络连接或 Ticket 是否正确。</p>"

    return render_template_string(HTML_PAGE)

def open_browser():
    import time
    time.sleep(1.5)
    webbrowser.open("http://127.0.0.1:5000")

if __name__ == "__main__":
    threading.Thread(target=open_browser).start()
    app.run(port=5000, debug=False)