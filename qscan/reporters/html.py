"""Self-contained interactive HTML report."""

from html import escape
from pathlib import Path
import re
from typing import Dict, List

from ..models import ScanResult


LABELS = {
    "critical": "严重", "high": "高风险", "medium": "中风险", "low": "低风险", "info": "提示",
    "syntax": "语法", "naming": "命名", "logic": "逻辑", "optimization": "优化",
    "logging": "日志", "security": "安全", "maintainability": "可维护性",
    "style": "代码风格", "complexity": "复杂度", "duplication": "重复代码", "scanner": "扫描器",
}


def _e(value: object) -> str:
    return escape(str(value), quote=True)


def _issue_cards(result: ScanResult) -> str:
    if not result.issues:
        return '<div class="empty">✨ 未发现规则覆盖范围内的问题</div>'
    cards: List[str] = []
    for issue in result.issues:
        excerpt = ""
        if issue.excerpt:
            excerpt = '<pre><code>%s</code></pre>' % _e(issue.excerpt)
        repeat = '<span class="repeat">×%d</span>' % issue.occurrences if issue.occurrences > 1 else ""
        search = " ".join((issue.rule_id, issue.category, issue.message, issue.path, issue.suggestion)).lower()
        cards.append(
            '<article class="issue" data-severity="%s" data-category="%s" data-search="%s">'
            '<div class="issue-head"><span class="badge %s">%s</span><code class="rule">%s</code>%s'
            '<span class="category">%s</span></div>'
            '<h3>%s</h3><a class="location" href="file:///%s">%s:%d:%d</a>%s'
            '<p class="suggestion"><strong>建议</strong> %s</p></article>' % (
                _e(issue.severity), _e(issue.category), _e(search), _e(issue.severity),
                _e(LABELS.get(issue.severity, issue.severity)), _e(issue.rule_id), repeat,
                _e(LABELS.get(issue.category, issue.category)), _e(issue.message),
                _e((Path(result.root) / Path(issue.path)).as_posix()), _e(issue.path), issue.line, issue.column,
                excerpt, _e(issue.suggestion),
            )
        )
    return "\n".join(cards)


def _category_bars(counts: Dict[str, int]) -> str:
    if not counts:
        return '<div class="empty compact">暂无问题</div>'
    maximum = max(counts.values())
    rows = []
    for name, count in counts.items():
        width = max(3, round(count * 100 / maximum))
        rows.append(
            '<div class="bar-row"><span>%s</span><div class="bar-track"><i style="width:%d%%"></i></div><b>%d</b></div>'
            % (_e(LABELS.get(name, name)), width, count)
        )
    return "".join(rows)


def _file_rows(result: ScanResult) -> str:
    rows = []
    for item in result.files:
        score_class = "good" if item.score >= 80 else ("warn" if item.score >= 60 else "bad")
        rows.append(
            '<tr><td title="%s"><span class="file-name">%s</span></td><td>%s</td>'
            '<td>%d</td><td>%d</td><td>%d</td><td><span class="score-pill %s">%.1f</span></td></tr>' % (
                _e(item.path), _e(item.path), _e(item.language), item.lines,
                item.functions, item.complexity, score_class, item.score,
            )
        )
    return "".join(rows) or '<tr><td colspan="6" class="empty">没有可扫描文件</td></tr>'


def write_html(result: ScanResult, path: Path) -> None:
    counts = result.severity_counts()
    template = r'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>QScan 代码质量报告</title>
<style>
:root{--bg:#f4f6fb;--panel:#fff;--ink:#172033;--muted:#697386;--line:#e7eaf0;--accent:#4f46e5;--critical:#b42318;--high:#d92d20;--medium:#e07916;--low:#2563eb;--info:#667085;--shadow:0 10px 30px rgba(20,29,50,.07)}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.6 Inter,"Microsoft YaHei",system-ui,sans-serif}a{color:inherit}
.hero{background:linear-gradient(125deg,#111827 0%,#312e81 60%,#4f46e5 100%);color:#fff;padding:42px 24px 92px}.wrap{max-width:1180px;margin:auto}.brand{display:flex;align-items:center;gap:12px;font-size:13px;letter-spacing:.08em;text-transform:uppercase;opacity:.86}.logo{display:grid;place-items:center;width:34px;height:34px;border-radius:10px;background:rgba(255,255,255,.16);font-weight:800}.hero h1{font-size:34px;margin:24px 0 8px;line-height:1.2}.hero p{margin:0;color:#dbe1ff;word-break:break-all}.dashboard{margin-top:-60px}.grid{display:grid;grid-template-columns:repeat(12,1fr);gap:18px}.panel{background:var(--panel);border:1px solid rgba(231,234,240,.7);border-radius:16px;box-shadow:var(--shadow);padding:22px}.score-panel{grid-column:span 4;display:flex;align-items:center;gap:22px}.score-ring{--score:SCORE_DEG;display:grid;place-items:center;min-width:126px;height:126px;border-radius:50%;background:conic-gradient(#6d5dfc var(--score),#eceef5 0);position:relative}.score-ring:after{content:"";position:absolute;inset:10px;background:#fff;border-radius:50%}.score-value{z-index:1;text-align:center}.score-value strong{display:block;font-size:34px;line-height:1}.score-value span{color:var(--muted);font-size:12px}.grade{font-size:42px;font-weight:800;color:var(--accent);line-height:1}.score-copy p{color:var(--muted);margin:4px 0 0}.severity-panel{grid-column:span 8}.severity-grid{display:grid;grid-template-columns:repeat(5,1fr);gap:12px}.sev{padding:14px;border-radius:12px;background:#f8f9fc}.sev b{font-size:25px;display:block}.sev span{color:var(--muted)}.sev.critical b{color:var(--critical)}.sev.high b{color:var(--high)}.sev.medium b{color:var(--medium)}.sev.low b{color:var(--low)}
.stats{grid-column:span 12;display:grid;grid-template-columns:repeat(5,1fr);padding:0}.stat{padding:18px 22px;border-right:1px solid var(--line)}.stat:last-child{border:0}.stat b{display:block;font-size:21px}.stat span{color:var(--muted)}.categories{grid-column:span 5}.files-summary{grid-column:span 7}.panel h2{font-size:17px;margin:0 0 18px}.bar-row{display:grid;grid-template-columns:76px 1fr 32px;align-items:center;gap:10px;margin:11px 0}.bar-track{height:8px;background:#eef0f6;border-radius:9px;overflow:hidden}.bar-track i{display:block;height:100%;background:linear-gradient(90deg,#8b5cf6,#4f46e5);border-radius:9px}.bar-row b{text-align:right}.section{margin-top:28px}.toolbar{display:flex;gap:10px;flex-wrap:wrap;margin-bottom:16px}.search{flex:1;min-width:220px;border:1px solid var(--line);background:#fff;border-radius:10px;padding:10px 13px;font:inherit}.filter{border:1px solid var(--line);background:#fff;border-radius:10px;padding:9px 12px;cursor:pointer;color:var(--muted)}.filter.active{border-color:var(--accent);color:var(--accent);background:#f3f1ff}.issue-list{display:grid;gap:12px}.issue{background:#fff;border:1px solid var(--line);border-left:4px solid var(--info);border-radius:12px;padding:17px 20px}.issue[data-severity=critical]{border-left-color:var(--critical)}.issue[data-severity=high]{border-left-color:var(--high)}.issue[data-severity=medium]{border-left-color:var(--medium)}.issue[data-severity=low]{border-left-color:var(--low)}.issue-head{display:flex;align-items:center;gap:9px}.badge{padding:2px 8px;border-radius:20px;background:#f2f4f7;color:var(--info);font-size:12px}.badge.critical,.badge.high{background:#fff0ef;color:var(--high)}.badge.medium{background:#fff6e9;color:#b54708}.badge.low{background:#eff6ff;color:var(--low)}.rule{color:var(--muted)}.category{margin-left:auto;color:var(--muted);font-size:12px}.repeat{font-size:11px;background:#f2f4f7;border-radius:10px;padding:0 6px}.issue h3{font-size:16px;margin:10px 0 1px}.location{color:var(--accent);font-size:12px;text-decoration:none}.suggestion{margin:10px 0 0;color:#49546a}.suggestion strong{color:var(--ink);margin-right:6px}pre{background:#151b2b;color:#dce3f6;padding:10px 12px;border-radius:8px;overflow:auto;margin:11px 0 0;font-size:12px}.table-wrap{overflow:auto;max-height:440px}table{width:100%;border-collapse:collapse}th,td{text-align:left;padding:11px 12px;border-bottom:1px solid var(--line);white-space:nowrap}th{position:sticky;top:0;background:#fff;color:var(--muted);font-size:12px}.file-name{display:block;max-width:390px;overflow:hidden;text-overflow:ellipsis}.score-pill{display:inline-block;min-width:48px;text-align:center;border-radius:14px;padding:2px 7px;background:#eaf8f0;color:#157348}.score-pill.warn{background:#fff6e9;color:#b54708}.score-pill.bad{background:#fff0ef;color:#b42318}.empty{text-align:center;padding:40px;color:var(--muted);background:#fff;border-radius:12px}.empty.compact{padding:20px;background:#f8f9fc}.hidden{display:none!important}.footer{text-align:center;color:var(--muted);padding:34px 16px 45px;font-size:12px}
@media(max-width:800px){.score-panel,.severity-panel,.categories,.files-summary{grid-column:span 12}.severity-grid,.stats{grid-template-columns:repeat(2,1fr)}.stat{border-bottom:1px solid var(--line)}.hero{padding-top:28px}.hero h1{font-size:27px}}
</style></head><body>
<header class="hero"><div class="wrap"><div class="brand"><span class="logo">Q</span>QScan · Code Intelligence</div><h1>代码质量检测报告</h1><p>ROOT_PATH</p></div></header>
<main class="wrap dashboard"><div class="grid">
<section class="panel score-panel"><div class="score-ring"><div class="score-value"><strong>SCORE</strong><span>/ 100</span></div></div><div class="score-copy"><div class="grade">GRADE</div><p>综合质量等级</p></div></section>
<section class="panel severity-panel"><h2>风险分布</h2><div class="severity-grid">
<div class="sev critical"><b>COUNT_CRITICAL</b><span>严重</span></div><div class="sev high"><b>COUNT_HIGH</b><span>高风险</span></div><div class="sev medium"><b>COUNT_MEDIUM</b><span>中风险</span></div><div class="sev low"><b>COUNT_LOW</b><span>低风险</span></div><div class="sev"><b>COUNT_INFO</b><span>提示</span></div>
</div></section>
<section class="panel stats"><div class="stat"><b>SCANNED</b><span>扫描文件</span></div><div class="stat"><b>SOURCE_FILES</b><span>源码文件</span></div><div class="stat"><b>LOG_FILES</b><span>日志文件</span></div><div class="stat"><b>TOTAL_LINES</b><span>总行数</span></div><div class="stat"><b>DURATIONs</b><span>扫描耗时</span></div></section>
<section class="panel categories"><h2>问题类别</h2>CATEGORY_BARS</section>
<section class="panel files-summary"><h2>文件质量（低分优先）</h2><div class="table-wrap"><table><thead><tr><th>文件</th><th>语言</th><th>行数</th><th>函数</th><th>复杂度</th><th>评分</th></tr></thead><tbody>FILE_ROWS</tbody></table></div></section>
</div>
<section class="section"><h2>问题明细 <small id="visibleCount">ISSUE_COUNT 项</small></h2><div class="toolbar"><input id="search" class="search" placeholder="搜索规则、文件、问题或建议…"><button class="filter active" data-sev="all">全部</button><button class="filter" data-sev="critical">严重</button><button class="filter" data-sev="high">高风险</button><button class="filter" data-sev="medium">中风险</button><button class="filter" data-sev="low">低风险</button><button class="filter" data-sev="info">提示</button></div><div class="issue-list" id="issues">ISSUE_CARDS</div></section>
</main><footer class="footer">QScan SCANNER_VERSION · GENERATED_AT · 静态分析结果需结合业务语境人工复核</footer>
<script>
(()=>{let severity='all';const cards=[...document.querySelectorAll('.issue')],search=document.querySelector('#search'),count=document.querySelector('#visibleCount');function apply(){const query=(search.value||'').trim().toLowerCase();let shown=0;cards.forEach(card=>{const ok=(severity==='all'||card.dataset.severity===severity)&&(!query||card.dataset.search.includes(query));card.classList.toggle('hidden',!ok);if(ok)shown++});count.textContent=shown+' 项'}document.querySelectorAll('.filter').forEach(button=>button.addEventListener('click',()=>{document.querySelectorAll('.filter').forEach(x=>x.classList.remove('active'));button.classList.add('active');severity=button.dataset.sev;apply()}));search.addEventListener('input',apply)})();
</script></body></html>'''
    replacements = {
        "SCORE_DEG": "%gdeg" % (result.score * 3.6), "ROOT_PATH": _e(result.root),
        "SCORE": "%.1f" % result.score, "GRADE": _e(result.grade),
        "COUNT_CRITICAL": str(counts["critical"]), "COUNT_HIGH": str(counts["high"]),
        "COUNT_MEDIUM": str(counts["medium"]), "COUNT_LOW": str(counts["low"]),
        "COUNT_INFO": str(counts["info"]), "SCANNED": str(result.stats.scanned_files),
        "SOURCE_FILES": str(result.stats.source_files), "LOG_FILES": str(result.stats.log_files),
        "TOTAL_LINES": str(result.stats.total_lines), "DURATION": ("%.3f" % result.stats.duration_seconds),
        "CATEGORY_BARS": _category_bars(result.category_counts()), "FILE_ROWS": _file_rows(result),
        "ISSUE_COUNT": str(len(result.issues)), "ISSUE_CARDS": _issue_cards(result),
        "SCANNER_VERSION": _e(result.scanner_version), "GENERATED_AT": _e(result.generated_at),
    }
    # A single substitution pass prevents report content that contains words such as
    # "SCORE" from being mistaken for a template placeholder.
    token_pattern = re.compile("|".join(re.escape(token) for token in sorted(replacements, key=len, reverse=True)))
    template = token_pattern.sub(lambda match: replacements[match.group(0)], template)
    path.write_text(template, encoding="utf-8")
