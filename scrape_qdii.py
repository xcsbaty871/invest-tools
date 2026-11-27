"""
QDII 基金限购数据爬虫
数据源: 天天基金 mobapi (fundmobapi.eastmoney.com / FundMNBasicInformation)
字段映射:
  SGZT   申购状态: 开放申购 / 限大额 / 暂停申购
  MAXSG  单日最大申购金额(元) —— "限大额"时的限购额度
  SYL_Y  近一年涨幅(%)
  ENDNAV 资产净值(元) -> 折算亿元
输出: data/qdii-data.json
运行方式: python3 scrape_qdii.py
"""

import json
import sys
import time
import urllib.request
from datetime import datetime

API = ('https://fundmobapi.eastmoney.com/FundMNewApi/FundMNBasicInformation'
       '?FCODE={code}&deviceid=Wap&plat=Wap&product=EFund&version=6.2.8')
HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36',
    'Referer': 'https://fund.eastmoney.com/',
}

# 监控清单 (code, type): nasdaq=纳斯达克100, sp500=标普500
FUNDS = [
    # ── 纳斯达克100 ──
    ('000834', 'nasdaq'), ('008971', 'nasdaq'), ('016452', 'nasdaq'), ('016453', 'nasdaq'),
    ('019736', 'nasdaq'), ('019737', 'nasdaq'), ('018966', 'nasdaq'), ('018967', 'nasdaq'),
    ('539001', 'nasdaq'), ('012752', 'nasdaq'), ('019172', 'nasdaq'), ('019173', 'nasdaq'),
    ('018043', 'nasdaq'), ('018044', 'nasdaq'), ('019547', 'nasdaq'), ('019548', 'nasdaq'),
    ('019441', 'nasdaq'), ('019442', 'nasdaq'), ('270042', 'nasdaq'), ('006479', 'nasdaq'),
    ('040046', 'nasdaq'), ('014978', 'nasdaq'), ('019524', 'nasdaq'), ('019525', 'nasdaq'),
    ('160213', 'nasdaq'), ('161130', 'nasdaq'), ('016532', 'nasdaq'), ('015299', 'nasdaq'),
    ('016533', 'nasdaq'), ('012870', 'nasdaq'), ('015300', 'nasdaq'),
    # ── 标普500 ──
    ('050025', 'sp500'), ('006075', 'sp500'), ('017641', 'sp500'), ('019305', 'sp500'),
    ('007721', 'sp500'), ('007722', 'sp500'), ('161125', 'sp500'), ('018064', 'sp500'),
    ('012860', 'sp500'), ('017028', 'sp500'), ('018065', 'sp500'), ('017030', 'sp500'),
]


def fetch_one(code, retries=2):
    """抓取单只基金基本信息，失败返回 None"""
    url = API.format(code=code)
    for i in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode('utf-8'))['Datas']
            return data
        except Exception as e:
            if i == retries:
                print(f'  ✗ {code} 抓取失败: {e}')
                return None
            time.sleep(1.5)


def parse(code, ftype, d):
    """接口字段 -> 页面渲染结构"""
    sgzt = (d.get('SGZT') or '').strip()
    maxsg = (d.get('MAXSG') or '').strip()
    syl_y = (d.get('SYL_Y') or '').strip()
    endnav = d.get('ENDNAV')

    # 状态与限额判定
    if sgzt == '开放申购':
        status, limit = 'open', None          # 不限额
    elif sgzt == '限大额':
        status = 'open'
        try:
            limit = int(float(maxsg))
        except ValueError:
            limit = None                      # 状态限大额但无数值，按不限额兜底并保留原文
    else:                                     # 暂停申购 / 封闭期 / 其他
        status, limit = 'paused', 0

    try:
        ret = round(float(syl_y), 2)
    except ValueError:
        ret = None

    try:
        scale = round(float(endnav) / 1e8, 2)
    except (TypeError, ValueError):
        scale = None

    return {
        'code': code,
        'type': ftype,
        'name': d.get('SHORTNAME') or code,
        'status': status,
        'limit': limit,
        'ret': ret,
        'scale': scale,
        'sgzt': sgzt,                          # 原始申购状态，页面兜底展示
        'nav_date': d.get('FSRQ') or '',       # 净值日期，即涨幅口径截止日
    }


def main():
    now = datetime.now().strftime('%Y-%m-%d %H:%M')
    print(f'[{now}] 开始抓取 {len(FUNDS)} 只 QDII 基金...')

    funds, failed = [], []
    for i, (code, ftype) in enumerate(FUNDS):
        d = fetch_one(code)
        if d is None:
            failed.append(code)
            continue
        funds.append(parse(code, ftype, d))
        time.sleep(0.4)

    print(f'成功 {len(funds)} / 失败 {len(failed)}')

    # 失败过多视为数据不可信，退出报错（Actions 不提交）
    if len(failed) > max(3, len(FUNDS) // 3):
        print('失败比例过高，放弃本次更新')
        sys.exit(1)

    if failed:
        print(f'失败清单: {", ".join(failed)}')

    out = {
        'updated_at': f'{now} 北京时间',
        'source': '天天基金 fundmobapi FundMNBasicInformation',
        'failed': failed,
        'funds': funds,
    }
    with open('data/qdii-data.json', 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(f"✅ 已写入 data/qdii-data.json (updated_at={out['updated_at']})")

    # 摘要
    paused = [f['code'] for f in funds if f['status'] == 'paused']
    limited = [(f['code'], f['limit']) for f in funds if f['status'] == 'open' and f['limit']]
    free = [f['code'] for f in funds if f['status'] == 'open' and not f['limit']]
    print(f'暂停申购 {len(paused)} 只 | 限大额 {len(limited)} 只 | 不限额 {len(free)} 只')
    if limited:
        best = max(limited, key=lambda x: x[1])
        print(f'当前最宽松: {best[0]} 每日 {best[1]} 元')


if __name__ == '__main__':
    main()
