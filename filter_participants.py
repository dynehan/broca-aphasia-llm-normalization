"""
filter_participants.py  (v2 — Baycrest 구조 맞춤)
=================================================
0demographics_all.xlsx 를 읽어 참가자를 필터링한다.

필터 조건
  - Group에 'nonfluent' 포함 (stroke nonfluent aphasia)
  - Cinderella exists? == 'Yes'
  - (선택) WAB AQ >= min_aq : 개별 xlsx 파일에서 추출 시도

사용법:
    python filter_participants.py \
        --demo_xlsx  ~/Downloads/Baycrest/PWA/0docs/0demographics_all.xlsx \
        --indiv_dir  ~/Downloads/Baycrest/PWA/0docs \
        --output_json filtered_ids.json \
        --min_aq 25

pip 의존:
    pip install openpyxl python-docx
"""

import re
import json
import argparse
from pathlib import Path

try:
    import openpyxl
except ImportError:
    raise ImportError("`pip install openpyxl` 를 실행하세요.")


# ──────────────────────────────────────────────
# 0demographics_all.xlsx 파싱
# ──────────────────────────────────────────────

def load_demographics(demo_xlsx: Path) -> list[dict]:
    wb = openpyxl.load_workbook(str(demo_xlsx))
    ws = wb.active

    headers = [str(c.value).strip() if c.value else '' for c in ws[1]]
    records = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        rec = {headers[i]: row[i] for i in range(len(headers))}
        records.append(rec)
    return records


# ──────────────────────────────────────────────
# 개별 참가자 xlsx 에서 WAB AQ 추출
# ──────────────────────────────────────────────

_WAB_AQ_RE = re.compile(r'wab[-\s]?aq|aphasia\s+quotient|\baq\b', re.IGNORECASE)
_NUMBER_RE = re.compile(r'[\d]+\.?[\d]*')


def extract_wab_aq_from_xlsx(filepath: Path) -> float | None:
    """개별 참가자 xlsx 에서 WAB AQ 숫자를 찾아 반환."""
    try:
        wb = openpyxl.load_workbook(str(filepath))
    except Exception:
        return None

    for ws in wb.worksheets:
        for row in ws.iter_rows():
            cells = [str(c.value).strip() if c.value is not None else '' for c in row]
            for i, cell in enumerate(cells):
                if _WAB_AQ_RE.search(cell):
                    # 같은 행에서 오른쪽 셀들에서 숫자 찾기
                    for j in range(i + 1, min(i + 5, len(cells))):
                        m = _NUMBER_RE.search(cells[j])
                        if m:
                            try:
                                val = float(m.group())
                                if 0 <= val <= 100:   # WAB AQ 범위
                                    return val
                            except ValueError:
                                pass
    return None


def extract_wab_aq_from_docx(filepath: Path) -> float | None:
    """개별 참가자 docx 에서 WAB AQ 숫자를 찾아 반환."""
    try:
        import docx
        doc = docx.Document(str(filepath))
    except Exception:
        return None

    all_text = '\n'.join(p.text for p in doc.paragraphs)
    for table in doc.tables:
        for row in table.rows:
            row_text = '\t'.join(c.text for c in row.cells)
            all_text += '\n' + row_text

    # WAB AQ 패턴 매칭
    patterns = [
        re.compile(r'WAB[-\s]?AQ\s*[=:\t]\s*([\d.]+)', re.IGNORECASE),
        re.compile(r'Aphasia\s+Quotient\s*[=:\t]\s*([\d.]+)', re.IGNORECASE),
        re.compile(r'\bAQ\s*[=:\t]\s*([\d.]+)', re.IGNORECASE),
    ]
    for p in patterns:
        m = p.search(all_text)
        if m:
            try:
                return float(m.group(1))
            except ValueError:
                pass
    return None


def get_wab_aq(subject_id, indiv_dir: Path | None) -> float | None:
    """개별 파일에서 WAB AQ 조회. 파일 없으면 None."""
    if indiv_dir is None:
        return None

    sid = str(subject_id)
    # xlsx 먼저, 없으면 docx, 없으면 doc
    for ext, fn in [('.xlsx', extract_wab_aq_from_xlsx),
                    ('.docx', extract_wab_aq_from_docx),
                    ('.doc',  extract_wab_aq_from_docx)]:
        fp = indiv_dir / f'{sid}{ext}'
        if fp.exists():
            val = fn(fp)
            if val is not None:
                return val
    return None


# ──────────────────────────────────────────────
# 필터링 메인
# ──────────────────────────────────────────────

def filter_pwa(
    demo_xlsx: Path,
    indiv_dir: Path | None = None,
    min_aq: float = 25.0,
) -> dict:

    records = load_demographics(demo_xlsx)
    included = []
    excluded = {}
    all_pwa  = []

    for rec in records:
        sid   = rec.get('Subject ID', '')
        group = str(rec.get('Group', '') or '')
        cind  = str(rec.get('Cinderella exists?', '') or '')

        # nonfluent stroke 만
        if 'nonfluent' not in group.lower():
            continue

        wab_aq = get_wab_aq(sid, indiv_dir)

        entry = {
            'id':        str(sid),
            'group':     group,
            'cinderella': cind,
            'wab_aq':    wab_aq,
        }
        all_pwa.append(entry)

        # Cinderella 없으면 제외
        if cind.strip().lower() != 'yes':
            reason = 'Cinderella 데이터 없음'
            excluded[str(sid)] = reason
            print(f'  [EXCLUDED] ID={sid:6} | {group:35s} | {reason}')
            continue

        # WAB AQ 체크 (개별 파일이 있을 때만)
        if wab_aq is not None and wab_aq < min_aq:
            reason = f'WAB AQ {wab_aq} < {min_aq}'
            excluded[str(sid)] = reason
            print(f'  [EXCLUDED] ID={sid:6} | {group:35s} | AQ={wab_aq} | {reason}')
            continue

        aq_str = str(wab_aq) if wab_aq is not None else '확인필요'
        included.append(str(sid))
        print(f'  [INCLUDED] ID={sid:6} | {group:35s} | AQ={aq_str}')

    print(f'\n[결과] 포함: {len(included)}명 / 제외: {len(excluded)}명')
    print(f'       포함 ID: {included}')

    return {
        'included':        included,
        'excluded':        excluded,
        'all_pwa':         all_pwa,
    }


# ──────────────────────────────────────────────
# CLI
# ──────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--demo_xlsx',    required=True,
                        help='0demographics_all.xlsx 경로')
    parser.add_argument('--indiv_dir',    default=None,
                        help='개별 참가자 xlsx/docx 폴더 (WAB AQ 추출용, 선택)')
    parser.add_argument('--output_json',  default='filtered_ids.json')
    parser.add_argument('--min_aq',       type=float, default=25.0)
    args = parser.parse_args()

    demo_path  = Path(args.demo_xlsx).expanduser()
    indiv_path = Path(args.indiv_dir).expanduser() if args.indiv_dir else None

    result = filter_pwa(demo_path, indiv_path, args.min_aq)

    out = Path(args.output_json)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'\n[DONE] {out} 저장 완료')


if __name__ == '__main__':
    main()