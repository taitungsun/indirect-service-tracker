"""IST 自動測試（Playwright + Chromium，以 file:// 開啟）。
用法：python -I tests/test_ist.py [IST_vX.Y.html]   （預設取 repo 裡版本號最大的主程式）
測試資料一律虛構。"""
import json, pathlib, re, sys, tempfile
sys.stdout.reconfigure(encoding="utf-8")  # Windows 主控台預設 cp950，印不出部分字元（python -I 不讀 PYTHONIOENCODING）
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
def newest():
    fs = [f for f in ROOT.glob('IST_v*.html')]
    ver = lambda f: tuple(int(x) for x in re.findall(r'\d+', f.stem))
    return max(fs, key=ver)
HTML = pathlib.Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else newest()
URL = HTML.as_uri()

results = []
def ok(name, cond, detail=''):
    results.append((bool(cond), name, detail))

def fill_record(pg, name, summary='測試摘要'):
    pg.evaluate("switchTab('record')")
    pg.fill('#dateRoc', '115/11/03'); pg.dispatch_event('#dateRoc', 'change')
    pg.select_option('#sessions', '2')
    pg.fill('#studentName', name)
    pg.select_option('#target', '教師')
    pg.select_option('#mainCategory', index=1)
    pg.fill('#summary', summary)
    pg.click('#submitBtn')

def toast(pg):
    return pg.inner_text('#saveAlert').strip()

with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(accept_downloads=True)
    external = []
    ctx.route(re.compile(r'^https?://'), lambda r: (external.append(r.request.url), r.abort()))
    pg = ctx.new_page(); errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    msgs = []
    def dlg(d):
        msgs.append(d.message); d.accept()
    pg.on('dialog', dlg)
    pg.goto(URL); pg.wait_for_load_state('load')

    ver = pg.evaluate('APP_VERSION')
    ok('版本號與檔名一致', ver in HTML.name.replace('_', ''), ver)
    tabs = pg.locator('.tab-btn').all_inner_texts()
    ok('頁籤：新增紀錄、歷史紀錄、成果報告、系統設定', tabs == ['新增紀錄', '歷史紀錄', '成果報告', '系統設定'], tabs)
    ok('沒有英文小標', pg.locator('.eyebrow').count() == 0)
    ok('分頁名稱「間接服務紀錄系統 IST」', pg.title() == '間接服務紀錄系統 IST', pg.title())
    t2 = pg.evaluate("(() => { window.dispatchEvent(new Event('beforeprint')); const a = document.title; window.dispatchEvent(new Event('afterprint')); return [a, document.title]; })()")
    ok('列印時換成報告標題、印完恢復', t2 == ['間接服務成果報告', '間接服務紀錄系統 IST'], t2)
    html = HTML.read_text(encoding='utf-8')
    ok('沒有 Google 字型', 'googleapis' not in html and 'gstatic' not in html)

    ok('新增頁標題「新增紀錄」（與頁籤相同）', pg.inner_text('#formTitle') == '新增紀錄')
    pg.evaluate("switchTab('settings')")
    ok('設定頁標題「系統設定」', pg.inner_text('#settings-tab h2') == '系統設定')
    heads = pg.locator('#settings-tab h3').all_inner_texts()
    ok('區塊：學校資訊、備份與還原、學年度歸檔、資料使用量', heads == ['學校資訊', '備份與還原', '學年度歸檔', '資料使用量'], heads)
    al = pg.locator('#archiveSection .backup-btns button').all_inner_texts()
    ok('學年度歸檔區：下載歸檔備份、唯讀開啟備份', al == ['下載歸檔備份', '唯讀開啟備份'], al)
    btns = pg.locator('#backupNormal .backup-btns button').all_inner_texts()
    ok('備份區按鈕順序', btns == ['下載備份', '還原備份', '清除資料'], btns)
    cls = pg.locator('#backupNormal .backup-btns button').evaluate_all('bs => bs.map(b => b.className)')
    ok('按鈕樣式：主要、一般、危險', cls == ['', 'btn-sec', 'btn-danger'], cls)
    ok('備份區說明只有一行', pg.locator('#backupNormal p.hint').inner_text() == '資料只存在這台電腦的瀏覽器，請定期下載備份。')
    ok('平常不顯示「結束檢視」', not pg.locator('#backupView').is_visible())

    # 新增、錯誤訊息
    pg.evaluate("switchTab('record')")
    pg.fill('#studentName', ''); pg.click('#submitBtn')
    ok('錯誤訊息不加「錯誤：」', not toast(pg).startswith('錯誤'), toast(pg))
    fill_record(pg, '王小明')
    ok('新增後提示「已新增紀錄」', toast(pg) == '已新增紀錄', toast(pg))
    fill_record(pg, '李小華、陳大同')
    ok('兩筆紀錄', pg.evaluate('records.length') == 2)

    # 歷史紀錄：筆數不與表格重疊
    pg.evaluate("switchTab('list')")
    cnt = pg.locator('#recordCount').bounding_box(); tbl = pg.locator('#dataTable').bounding_box()
    ok('「共 N 筆」在表格上方、不重疊', cnt['y'] + cnt['height'] <= tbl['y'] + 0.5, (cnt, tbl))
    ok('筆數文字', pg.inner_text('#recordCount') == '共 2 筆')

    # v1.8：歷史紀錄最新的在最上面（日期新者在前；同一天後輸入的在前）
    pg.evaluate("records.push({id: 1, date: '2026-12-05', sessions: 1, student: '新日期生', target: '教師', mainCategory: '其他', subCategory: '未指定', summary: ''},"
                " {id: 2, date: '2026-10-01', sessions: 1, student: '舊日期生', target: '教師', mainCategory: '其他', subCategory: '未指定', summary: ''}); renderTable()")
    order = pg.locator('#dataTable tbody tr td:nth-child(3)').all_inner_texts()
    ok('歷史紀錄最新的在最上面', order == ['新日期生', '李小華、陳大同', '王小明', '舊日期生'], order)

    # v1.8：成果報告只選一位學生時，標題改為「學習與行為輔導紀錄表」，列印檔名帶姓名
    pg.evaluate("switchTab('report'); updateFilterOptions(); setQuickRange('all')")
    ok('全部學生：標題「間接服務成果報告」', pg.inner_text('#reportTitle') == '間接服務成果報告')
    pg.select_option('#filterStudent', '李小華')
    ok('單一學生：標題「學習與行為輔導紀錄表」', pg.inner_text('#reportTitle') == '學習與行為輔導紀錄表', pg.inner_text('#reportTitle'))
    ok('單一學生：報告標頭列出學生', '學生：李小華' in pg.inner_text('#reportMeta'), pg.inner_text('#reportMeta'))
    ok('單一學生：只列該生紀錄（含多人紀錄）', pg.locator('#printRecordTable tbody tr').count() == 1)
    t3 = pg.evaluate("(() => { window.dispatchEvent(new Event('beforeprint')); const a = document.title; window.dispatchEvent(new Event('afterprint')); return [a, document.title]; })()")
    ok('單一學生列印檔名「學習與行為輔導紀錄表_姓名」、印完恢復', t3 == ['學習與行為輔導紀錄表_李小華', '間接服務紀錄系統 IST'], t3)
    pg.select_option('#filterStudent', 'all')
    ok('改回全部學生：標題恢復', pg.inner_text('#reportTitle') == '間接服務成果報告')
    pg.evaluate("records = records.filter(r => r.id > 2); saveData(); refreshAll()")

    # 民國年日期（v1.8，與 SEAM 相同）：輸入與顯示民國年，資料存西元
    pg.evaluate("switchTab('record')")
    for typed, iso in [('115/3/9', '2026-03-09'), ('1150309', '2026-03-09'), ('民國115年3月9日', '2026-03-09'), ('2026-03-09', '2026-03-09')]:
        pg.fill('#dateRoc', typed); pg.dispatch_event('#dateRoc', 'change')
        ok(f'日期輸入「{typed}」→ 存 {iso}、顯示 115/03/09', pg.input_value('#date') == iso and pg.input_value('#dateRoc') == '115/03/09', [pg.input_value('#date'), pg.input_value('#dateRoc')])
    pg.fill('#dateRoc', '115/2/30'); pg.dispatch_event('#dateRoc', 'change')
    ok('不存在的日期標紅', 'roc-invalid' in pg.get_attribute('#dateRoc', 'class'))
    n = pg.evaluate('records.length')
    pg.fill('#studentName', '日期測試生'); pg.select_option('#mainCategory', index=1); pg.click('#submitBtn')
    ok('日期無法辨識時擋下儲存', pg.evaluate('records.length') == n and '日期無法辨識' in toast(pg), toast(pg))
    pg.evaluate("resetForm()")
    ok('新增頁預設今天（民國年）', pg.input_value('#dateRoc') == pg.evaluate("isoToRoc(todayLocalISO())"))
    pg.evaluate("switchTab('list')")
    ok('歷史紀錄日期顯示民國年', pg.locator('#dataTable tbody tr:first-child td:first-child').inner_text() == '115/11/03')
    pg.fill('#searchInput', '115/11/03'); pg.dispatch_event('#searchInput', 'input'); pg.wait_for_timeout(400)
    ok('可用民國年搜尋', pg.inner_text('#recordCount') == '共 2 筆', pg.inner_text('#recordCount'))
    pg.fill('#searchInput', ''); pg.dispatch_event('#searchInput', 'input'); pg.wait_for_timeout(400)
    pg.evaluate("switchTab('report'); setQuickRange('semester')")
    t = pg.evaluate("academicTerm(todayLocalISO())")
    ok('本學期起訖顯示民國年', pg.input_value('#filterStartRoc') == pg.evaluate(f"isoToRoc('{t['semStart']}')") and pg.input_value('#filterStart') == t['semStart'])
    pg.fill('#filterStartRoc', '115/11/01'); pg.fill('#filterEndRoc', '115/11/30')
    pg.dispatch_event('#filterStartRoc', 'change'); pg.dispatch_event('#filterEndRoc', 'change')
    ok('報告依民國年輸入的期間篩選', pg.input_value('#filterStart') == '2026-11-01' and pg.locator('#printRecordTable tbody tr').count() == 2)
    ok('報告明細日期民國年', pg.locator('#printRecordTable tbody tr:first-child td:first-child').inner_text() == '115/11/03')
    ok('統計期間民國年', '統計期間：115/11/01 ～ 115/11/30' in pg.inner_text('#reportMeta'), pg.inner_text('#reportMeta'))
    pg.evaluate("setQuickRange('all')")

    # 學生姓名自動完成（v1.8）
    pg.evaluate("switchTab('record'); resetForm()")
    pg.click('#studentName'); pg.keyboard.type('小')
    sug = pg.locator('#studentSuggest li').all_inner_texts()
    ok('打「小」列出含「小」的姓名', set(sug) == {'王小明', '李小華'} and pg.is_visible('#studentSuggest'), sug)
    pg.keyboard.press('ArrowDown'); pg.keyboard.press('Enter')
    first = sug[0]
    ok('方向鍵＋Enter 選取姓名、不送出表單', pg.input_value('#studentName') == first and pg.is_hidden('#studentSuggest'), pg.input_value('#studentName'))
    pg.keyboard.type('、小')
    sug2 = pg.locator('#studentSuggest li').all_inner_texts()
    ok('第二位學生只列尚未輸入的姓名', first not in sug2 and len(sug2) == 1, sug2)
    pg.locator('#studentSuggest li').first.dispatch_event('mousedown')
    ok('點選姓名接在頓號後', pg.input_value('#studentName') == f"{first}、{sug2[0]}", pg.input_value('#studentName'))
    pg.keyboard.type('、陳'); pg.keyboard.press('Escape')
    ok('Esc 關閉建議', pg.is_hidden('#studentSuggest'))
    pg.evaluate("resetForm()")

    # 歷史紀錄：欄位對齊、摘要點選看全文（v1.8）
    pg.evaluate("records.forEach(r => r.summary = '第一行很長的摘要'.repeat(20)); saveData(); renderTable(); switchTab('list')")
    al = pg.evaluate("[...document.querySelectorAll('#dataTable tbody tr:first-child td')].map(td => getComputedStyle(td).textAlign)")
    ok('日期、節次、對象、操作置中；學生、項目、摘要靠左', al == ['center', 'center', 'left', 'center', 'left', 'left', 'center'], al)
    btn = pg.locator('#dataTable .sum-btn').first
    h1 = btn.bounding_box()['height']; btn.click(); h2 = btn.bounding_box()['height']
    ok('摘要預設一行，點選展開全文', h2 > h1 * 2 and btn.get_attribute('aria-expanded') == 'true', (h1, h2))
    btn.click()
    ok('再點一次收合', btn.bounding_box()['height'] == h1)

    # 表格格線（規範 v1.3e）：畫面上清單只畫橫線、最後一列無底線；列印完整格線 #D8CFB6
    pg.evaluate("switchTab('list')")
    bd = lambda sel: pg.evaluate(f"(() => {{ const c = getComputedStyle(document.querySelector('{sel}')); return [c.borderLeftWidth, c.borderRightWidth, c.borderBottomWidth]; }})()")
    ok('畫面：歷史紀錄只畫橫線', bd('#dataTable tbody tr:first-child td') == ['0px', '0px', '1px'], bd('#dataTable tbody tr:first-child td'))
    ok('畫面：最後一列不畫底線', bd('#dataTable tbody tr:last-child td')[2] == '0px')
    pg.emulate_media(media='print'); pg.evaluate("switchTab('report')")
    pc = pg.evaluate("(() => { const c = getComputedStyle(document.querySelector('#printRecordTable tbody tr:last-child td')); return [c.borderLeftWidth, c.borderBottomWidth, c.borderLeftColor]; })()")
    ok('列印：完整格線 #D8CFB6', pc == ['1px', '1px', 'rgb(216, 207, 182)'], pc)
    pg.emulate_media(media='screen')

    # 下載備份
    pg.evaluate("switchTab('settings')")
    with pg.expect_download() as dl:
        pg.click('.backup-btns >> text=下載備份')
    path = dl.value.path(); data = json.loads(pathlib.Path(path).read_text(encoding='utf-8'))
    ok('備份檔名', re.fullmatch(r'IST_\d{10}\.json', dl.value.suggested_filename), dl.value.suggested_filename)
    ok('備份最外層 app/version/exportedAt', data.get('app') == 'IST' and data.get('version') == ver and 'exportedAt' in data)
    ok('下載後提示「已下載備份檔」', toast(pg) == '已下載備份檔', toast(pg))


    # 清除資料：問兩次
    pg.click('.backup-btns >> text=清除資料')
    ok('清除資料問兩次', msgs[-2:] == ['確定要清除資料嗎？此動作無法復原，請先下載備份。', '再確認一次：真的要清除所有資料嗎？'], msgs)
    ok('清除後沒有紀錄', pg.evaluate('records.length') == 0)

    # 還原備份
    pg.set_input_files('#restoreFile', path)
    pg.wait_for_function('records.length === 2')
    ok('還原確認文字', any(m.startswith('目前 0 筆，備份檔 2 筆。還原會取代目前所有資料') for m in msgs), msgs[-1])
    ok('還原後提示「已還原備份」', toast(pg) == '已還原備份', toast(pg))

    # 擋下其他系統的備份
    tmp = pathlib.Path(tempfile.mkdtemp())
    for app, body in [('SEAM', {'app': 'SEAM', 'version': 'v1.6', 'students': [], 'budgetTables': []}),
                      ('SEIA', {'app': 'SEIA', 'version': 'beta', 'v': 1, 'cases': []})]:
        f = tmp / f'{app}.json'; f.write_text(json.dumps(body), encoding='utf-8')
        pg.set_input_files('#restoreFile', str(f))
        pg.wait_for_timeout(300)
        ok(f'擋下 {app} 備份', toast(pg) == f'這是 {app} 的備份檔，請在 {app} 還原，目前資料未變動' and pg.evaluate('records.length') == 2, toast(pg))

    # 狀態列與 7 天備份提醒（規範 11.1、13.3）
    pill = lambda: pg.inner_text('#savepill')
    banner = lambda: pg.locator('#backupBanner').is_visible()
    ok('狀態列不加 role=status', pg.get_attribute('#savepill', 'role') is None)
    box = pg.locator('#savepill').bounding_box(); vp = pg.viewport_size
    ok('狀態列固定在畫面右下角', pg.evaluate("getComputedStyle(document.getElementById('savepill')).position") == 'fixed'
       and box and vp['width'] - (box['x'] + box['width']) < 40 and vp['height'] - (box['y'] + box['height']) < 40, box)
    ok('狀態列有「儲存」「備份」按鈕', pg.locator('#savepill button').all_inner_texts() == ['儲存', '備份'])
    ok('還原後顯示已自動儲存時間', re.search(r'✓ 已自動儲存 \d\d:\d\d:\d\d', pill()), pill())
    def set_backup(days_ago):
        pg.evaluate(f"localStorage.setItem('ist_last_backup', new Date(Date.now() - {days_ago} * 86400000).toISOString()); refreshStorageInfo()")
    set_backup(6)
    ok('6 天：不逾期、不顯示提醒', '已逾' not in pill() and not banner(), pill())
    roc = pg.evaluate("(() => { const d = new Date(Date.now() - 6 * 86400000); return `${d.getFullYear() - 1911}/${String(d.getMonth() + 1).padStart(2, '0')}/${String(d.getDate()).padStart(2, '0')}`; })()")
    ok('上次備份以民國年顯示', f'上次備份 {roc}' in pill(), pill())
    set_backup(8)
    ok('8 天：狀態列標示「已逾 7 天」', '（已逾 7 天）' in pill(), pill())
    ok('8 天：頁面上方提醒', banner() and '已 8 天未備份' in pg.inner_text('#backupBannerText'), pg.inner_text('#backupBannerText'))
    ok('逾期時備份文字為警示色', 'stale' in pg.get_attribute('#savepill .bk', 'class'))
    pg.evaluate("localStorage.removeItem('ist_last_backup'); refreshStorageInfo()")
    ok('從未備份：狀態列「尚未備份」、頁面上方提醒', '｜尚未備份' in pill() and banner(), pill())
    with pg.expect_download():
        pg.click('#savepill button:text-is("備份")')
    ok('按狀態列「備份」後提醒消失', not banner() and '已逾' not in pill(), pill())
    pg.click('#savepill button:text-is("儲存")')
    ok('按「儲存」的提示', toast(pg) == '已儲存到這台電腦的瀏覽器', toast(pg))
    # 午夜顯示 00 時（不可出現 24）
    hh = pg.evaluate("(() => { lastSaved = new Date(2026, 10, 4, 0, 5, 9); updateStatusBar(); return document.getElementById('savepill').textContent; })()")
    ok('午夜顯示 00:05:09', '已自動儲存 00:05:09' in hh, hh)
    # 無法儲存時紅字
    bad = pg.evaluate("""(() => { const o = Storage.prototype.setItem; Storage.prototype.setItem = () => { throw new Error('quota'); };
        saveData(); Storage.prototype.setItem = o; const p = document.getElementById('savepill'); return [p.className, p.textContent]; })()""")
    ok('無法儲存時狀態列為紅色並提示', bad[0] == 'bad' and '儲存失敗：請勿關閉頁面，並盡快下載備份' in bad[1], bad)
    pg.evaluate('saveData()')
    ok('恢復後狀態列回到正常', pg.get_attribute('#savepill', 'class') == '')

    # v1.8：學年度歸檔提醒（8/1～9/30 出現；下載後同一學年度不再提醒）
    at_date = """(iso) => { const R = window.__R || Date, f = new R(iso + 'T10:00:00');
        window.__R = R; window.Date = class extends R { constructor(...a) { if (a.length) super(...a); else super(f.getTime()); } static now() { return f.getTime(); } }; }"""
    restore = "window.Date = window.__R"
    arcb = lambda: pg.locator('#archiveBanner').is_visible()
    pg.evaluate("settings.archivedYear = ''")
    pg.evaluate(at_date, '2027-07-31'); pg.evaluate('refreshStorageInfo()')
    ok('7 月不顯示歸檔提醒', not arcb())
    pg.evaluate(at_date, '2027-08-03'); pg.evaluate('refreshStorageInfo()')
    ok('8 月顯示上一學年度（115）歸檔提醒', arcb() and '115 學年度' in pg.inner_text('#archiveBannerText'), pg.inner_text('#archiveBannerText'))
    with pg.expect_download() as dla:
        pg.click('#archiveBanner button:text-is("下載歸檔備份")')
    ok('歸檔備份檔名 IST_115_archive.json', dla.value.suggested_filename == 'IST_115_archive.json', dla.value.suggested_filename)
    arc = json.loads(pathlib.Path(dla.value.path()).read_text(encoding='utf-8'))
    ok('歸檔備份是完整備份格式', arc.get('app') == 'IST' and len(arc['records']) == pg.evaluate('records.length') and arc['settings'].get('archivedYear') == '115')
    ok('下載後歸檔提醒消失', not arcb())
    pg.evaluate("saveSettings()")
    ok('改學校資訊不會清掉歸檔紀錄', pg.evaluate('settings.archivedYear') == '115')
    pg.evaluate("settings.archivedYear = ''"); pg.evaluate(at_date, '2027-09-30'); pg.evaluate('refreshStorageInfo()')
    ok('9/30 仍顯示', arcb())
    pg.evaluate(at_date, '2027-10-01'); pg.evaluate('refreshStorageInfo()')
    ok('10 月起不顯示', not arcb())
    pg.evaluate(restore); pg.evaluate('refreshStorageInfo()')
    pg.evaluate("switchTab('settings')")
    with pg.expect_download() as dlb:
        pg.click('#archiveSection button:text-is("下載歸檔備份")')
    ok('設定頁可隨時下載歸檔備份', re.fullmatch(r'IST_\d+_archive\.json', dlb.value.suggested_filename), dlb.value.suggested_filename)

    # v1.8：唯讀開啟備份（不寫進瀏覽器；結束檢視回到目前的資料）
    arc['records'][0]['student'] = '歸檔測試生'
    (tmp / 'IST_115_archive.json').write_text(json.dumps(arc, ensure_ascii=False), encoding='utf-8')
    stored = lambda: pg.evaluate("[localStorage.getItem('ist_records'), localStorage.getItem('ist_settings')]")
    before = stored(); n0 = pg.evaluate('records.length')
    pg.set_input_files('#viewFile', str(tmp / 'SEAM.json')); pg.wait_for_timeout(200)
    ok('唯讀開啟擋下 SEAM 備份', pg.evaluate('VIEW_ONLY') is None and toast(pg) == '這是 SEAM 的備份檔，請在 SEAM 開啟，目前資料未變動', toast(pg))
    pg.set_input_files('#viewFile', str(tmp / 'IST_115_archive.json')); pg.wait_for_timeout(200)
    ok('唯讀開啟後顯示備份檔的資料', pg.evaluate("records.some(r => r.student === '歸檔測試生')"))
    ok('上方顯示唯讀檢視與學年度', pg.locator('#viewBanner').is_visible() and '115 學年度歸檔' in pg.inner_text('#viewBannerText'), pg.inner_text('#viewBannerText'))
    ok('唯讀時不顯示備份與歸檔提醒', not banner() and not arcb())
    ok('唯讀時備份區只有「結束檢視」', not pg.locator('#backupNormal').is_visible() and pg.locator('#backupView button').all_inner_texts() == ['結束檢視'])
    ok('唯讀時不顯示學年度歸檔區', not pg.locator('#archiveSection').is_visible())
    ok('狀態列顯示唯讀', '唯讀檢視' in pill() and pg.locator('#savepill button').all_inner_texts() == ['結束檢視'], pill())
    fill_record(pg, '唯讀新增')
    ok('唯讀時新增紀錄不寫進瀏覽器', stored() == before)
    ok('唯讀時修改會提示不儲存', '不會儲存' in toast(pg), toast(pg))
    pg.evaluate("switchTab('settings')"); pg.fill('#settingTeacher', '唯讀老師'); pg.evaluate('saveSettings()')
    ok('唯讀時改設定不寫進瀏覽器', stored() == before)
    with pg.expect_navigation():
        pg.click('#viewBanner button:text-is("結束檢視")')
    pg.wait_for_load_state('load')
    ok('結束檢視回到目前的資料', pg.evaluate('VIEW_ONLY') is None and pg.evaluate('records.length') == n0
       and not pg.evaluate("records.some(r => r.student === '歸檔測試生' || r.student === '唯讀新增')") and stored() == before)

    # 夜間模式、列印
    pg.emulate_media(color_scheme='dark'); pg.reload(); pg.wait_for_load_state('load')
    ok('夜間模式跟隨電腦設定', pg.evaluate("document.documentElement.getAttribute('data-theme')") == 'dark')
    pg.emulate_media(media='print')
    ok('列印時隱藏頁籤', not pg.locator('.tab-btn').first.is_visible())
    ok('列印時隱藏狀態列', not pg.locator('#savepill').is_visible())
    # 成果報告明細表：長摘要、長網址不會把表格撐出紙張（V1.6 右側格線被裁掉）
    pg.emulate_media(media='screen')
    pg.evaluate("""records.push(normalizeRecord({ id: 1, date: '2026-11-01', sessions: 1, student: '測試甲', target: '教師', mainCategory: '其他',
        summary: 'https://example.org/averyveryverylongunbrokenstringwithoutspaces1234567890' + '很長的摘要'.repeat(40) })); saveData();
        switchTab('report'); generateReport();""")
    pg.set_viewport_size({'width': 718, 'height': 1000}); pg.emulate_media(media='print'); pg.wait_for_timeout(200)
    wid = pg.evaluate("(() => { const w = document.querySelector('#printRecordTable').parentElement; return [w.clientWidth, w.scrollWidth]; })()")
    ok('列印時明細表不超出紙張寬度', wid[1] <= wid[0], wid)

    ok('沒有對外請求', not external, external)
    ok('沒有 JS 錯誤', not errs, errs)
    b.close()

passed = sum(r[0] for r in results)
for good, name, detail in results:
    print(('PASS ' if good else 'FAIL ') + name + ('' if good or detail == '' else f'  ({detail})'))
print(f'\n{passed}/{len(results)} passed  ({HTML.name})')
sys.exit(0 if passed == len(results) else 1)
