"""
LLM API를 통한 발화 복원 자동 생성 스크립트
- annotation_tasks.json의 pwa_clean 발화를 LLM으로 복원
- 진행 상황 자동 저장 (중단 후 재시작 가능)
- 출력: llm_groundtruth.json

사용법:
    pip install groq
    export GROQ_API_KEY="<your-groq-api-key>"
    python generate_llm.py --input annotation_tasks.json --output llm_groundtruth.json

Groq API key 발급: https://console.groq.com
"""

import os
import json
import time
import argparse
# pyrefly: ignore [missing-import]
from groq import Groq

# ── 프롬프트 ─────────────────────────────────────────────────────
SYSTEM_PROMPT = """You are a linguistic expert specializing in aphasia rehabilitation.
Your task is to restore telegraphic utterances from Broca's aphasia patients into grammatically complete English sentences.

Broca's aphasia patients omit function words, grammatical morphemes, and connectives,
but largely preserve content words (nouns, verb roots, adjectives).

Rules:
1. Restore ONLY based on content words present in the input. Do NOT add meaning that isn't there.
2. If the utterance is already grammatically complete, return it as-is.
3. If the utterance is completely unrestorable (e.g., just a filler like "oh", "yeah"), return exactly: [SKIP]
4. Output ONLY the restored sentence. No explanation, no punctuation outside the sentence.
5. Capitalize the first letter. End with a period.

Context: All utterances are from a Cinderella story retelling task."""

def make_user_prompt(pwa_clean: str, severity: str, raw: str) -> str:
    return f"""Severity: {severity}
Original CHAT: {raw}
Cleaned utterance: {pwa_clean}

Restore this utterance into a grammatically complete sentence:"""


# ── API 호출 ─────────────────────────────────────────────────────
def call_groq(client, pwa_clean: str, severity: str, raw: str,
              model: str = "llama-3.3-70b-versatile") -> str:
    try:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user",   "content": make_user_prompt(pwa_clean, severity, raw)}
            ],
            temperature=0.1,
            max_tokens=128,
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        return f"[ERROR: {e}]"


# ── 진행 상황 저장/로드 ──────────────────────────────────────────
def load_progress(output_path: str) -> dict:
    """이미 처리된 결과 로드 (중단 후 재시작용)"""
    if os.path.exists(output_path):
        with open(output_path, encoding='utf-8') as f:
            results = json.load(f)
        done = {r['id'] for r in results}
        print(f"이전 진행 상황 로드: {len(done)}개 완료")
        return {r['id']: r for r in results}
    return {}


def save_progress(results: dict, output_path: str):
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(list(results.values()), f, ensure_ascii=False, indent=2)


# ── 메인 ─────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--input',   default='annotation_tasks.json')
    parser.add_argument('--output',  default='llm_groundtruth.json')
    parser.add_argument('--model',   default='llama-3.3-70b-versatile')
    parser.add_argument('--delay',   type=float, default=0.3,
                        help='API 호출 간격(초). Rate limit 오류 시 늘리기')
    parser.add_argument('--limit',   type=int,   default=None,
                        help='테스트용: 처음 N개만 처리')
    args = parser.parse_args()

    # API key 확인
    api_key = os.environ.get('GROQ_API_KEY')
    if not api_key:
        print("오류: GROQ_API_KEY 환경변수가 없습니다.")
        print("  export GROQ_API_KEY='your_key_here'")
        return

    client = Groq(api_key=api_key)

    # 입력 로드
    with open(args.input, encoding='utf-8') as f:
        tasks = json.load(f)

    if args.limit:
        tasks = tasks[:args.limit]
    print(f"처리 대상: {len(tasks)}개")

    # 이전 진행 상황 로드
    results = load_progress(args.output)
    done_ids = set(results.keys())

    skip_count  = 0
    error_count = 0

    for i, task in enumerate(tasks):
        task_id    = str(task.get('id', i))
        data       = task['data']
        pwa_clean  = data.get('pwa_clean', '').strip()
        pwa_raw    = data.get('pwa_raw',   '').strip()
        meta       = data.get('_meta', {})
        severity   = meta.get('severity', 'UNKNOWN')
        participant = meta.get('participant', '')
        utt_index  = meta.get('utt_index', i)

        # 이미 처리된 것 건너뜀
        if task_id in done_ids:
            continue

        # 빈 발화 건너뜀
        if not pwa_clean or pwa_clean in ['.', '?', '!']:
            results[task_id] = {
                'id': task_id, 'participant': participant,
                'utt_index': utt_index, 'severity': severity,
                'pwa_clean': pwa_clean, 'pwa_raw': pwa_raw,
                'restored': '[SKIP]', 'status': 'empty'
            }
            skip_count += 1
            continue

        # API 호출
        restored = call_groq(client, pwa_clean, severity, pwa_raw, args.model)

        status = 'error' if restored.startswith('[ERROR') else \
                 'skip'  if restored == '[SKIP]' else 'ok'
        if status == 'error':
            error_count += 1
        elif status == 'skip':
            skip_count += 1

        results[task_id] = {
            'id':          task_id,
            'participant': participant,
            'utt_index':   utt_index,
            'severity':    severity,
            'pwa_clean':   pwa_clean,
            'pwa_raw':     pwa_raw,
            'restored':    restored,
            'status':      status
        }

        # 50개마다 저장 + 진행 출력
        if (i + 1) % 50 == 0:
            save_progress(results, args.output)
            ok = sum(1 for r in results.values() if r['status'] == 'ok')
            print(f"  [{i+1}/{len(tasks)}] 완료:{ok} / 스킵:{skip_count} / 오류:{error_count}")

        time.sleep(args.delay)

    # 최종 저장
    save_progress(results, args.output)

    ok = sum(1 for r in results.values() if r['status'] == 'ok')
    print(f"\n완료!")
    print(f"  복원 성공: {ok}개")
    print(f"  스킵:     {skip_count}개")
    print(f"  오류:     {error_count}개")
    print(f"  저장 위치: {args.output}")


if __name__ == '__main__':
    main()