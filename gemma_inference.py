"""
Gemma2 Zero-shot / Few-shot 추론 스크립트 (Ollama 사용)
- S3: Zero-shot
- S4: Few-shot (train set에서 예시 3개 추출)

사전 준비:
    brew install ollama
    ollama serve          # 별도 터미널에서 실행
    ollama pull gemma2:2b

사용법:
    pip install ollama tqdm

    python gemma_inference.py --mode S3 --test test.json --train train.json
    python gemma_inference.py --mode S4 --test test.json --train train.json
"""

import json
import argparse
import random
import time
from tqdm import tqdm
import ollama


# ── 시스템 프롬프트 ───────────────────────────────────────────────
SYSTEM_PROMPT = """You are a linguistic expert specializing in aphasia rehabilitation.
Your task is to restore telegraphic utterances from Broca's aphasia patients into grammatically complete English sentences.

Broca's aphasia patients omit function words and grammatical morphemes but preserve content words.

Rules:
1. Restore ONLY based on content words present in the input. Do NOT add meaning that isn't there.
2. If the utterance is already grammatically complete, return it as-is.
3. Output ONLY the restored sentence. No explanation.
4. Capitalize the first letter. End with a period.

Context: All utterances are from a Cinderella story retelling task."""


def make_zero_shot_prompt(pwa_clean: str) -> str:
    return f'Restore this utterance: "{pwa_clean}"'


def make_few_shot_prompt(pwa_clean: str, examples: list) -> str:
    ex_text = '\n'.join(
        f'Input: "{e["pwa_clean"]}"\nOutput: "{e["restored"]}"'
        for e in examples
    )
    return f"""Here are examples of utterance restoration:

{ex_text}

Now restore this utterance: "{pwa_clean}" """


def sample_few_shot_examples(train_data: list, severity: str, n: int = 3, seed: int = 42) -> list:
    """같은 severity에서 n개, 없으면 전체에서 샘플링"""
    rng = random.Random(seed)
    same_sev = [d for d in train_data if d.get('severity') == severity]
    pool = same_sev if len(same_sev) >= n else train_data
    return rng.sample(pool, min(n, len(pool)))


def call_ollama(model: str, prompt: str, max_retries: int = 3) -> str:
    for attempt in range(max_retries):
        try:
            response = ollama.chat(
                model=model,
                messages=[
                    {'role': 'system', 'content': SYSTEM_PROMPT},
                    {'role': 'user',   'content': prompt},
                ],
                options={'temperature': 0.1, 'num_predict': 128}
            )
            return response['message']['content'].strip()
        except Exception as e:
            if attempt < max_retries - 1:
                time.sleep(2)
            else:
                return f'[ERROR: {e}]'


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--mode',    default='S3', choices=['S3', 'S4'])
    p.add_argument('--test',    default='test.json')
    p.add_argument('--train',   default='train.json',
                   help='few-shot 예시용 (S4에서 사용)')
    p.add_argument('--model',   default='gemma2:2b')
    p.add_argument('--outdir',  default='output')
    p.add_argument('--few_n',   type=int, default=3,
                   help='few-shot 예시 개수 (기본 3)')
    p.add_argument('--seed',    type=int, default=42)
    p.add_argument('--delay',   type=float, default=0.0)
    args = p.parse_args()

    import os
    os.makedirs(f'{args.outdir}/{args.mode}', exist_ok=True)

    # 데이터 로드
    with open(args.test, encoding='utf-8') as f:
        test_data = json.load(f)

    train_data = []
    if args.mode == 'S4':
        with open(args.train, encoding='utf-8') as f:
            train_data = json.load(f)
        print(f'Few-shot 예시 풀: {len(train_data)}개 (train set)')

    print(f'MODE: {args.mode}  |  모델: {args.model}  |  test: {len(test_data)}개')

    results = []
    errors  = 0

    for item in tqdm(test_data, desc=f'{args.mode} 추론 중'):
        pwa_clean = item['pwa_clean'].strip()
        severity  = item.get('severity', 'UNKNOWN')

        if args.mode == 'S3':
            prompt = make_zero_shot_prompt(pwa_clean)
        else:
            examples = sample_few_shot_examples(train_data, severity, args.few_n, args.seed)
            prompt   = make_few_shot_prompt(pwa_clean, examples)

        prediction = call_ollama(args.model, prompt)

        if prediction.startswith('[ERROR'):
            errors += 1

        results.append({
            'id':          item['id'],
            'participant': item['participant'],
            'severity':    severity,
            'pwa_clean':   pwa_clean,
            'reference':   item['restored'],
            'prediction':  prediction,
            'system':      args.mode,
        })

        if args.delay > 0:
            time.sleep(args.delay)

    # 저장
    out_path = f'{args.outdir}/{args.mode}/predictions_{args.mode}.json'
    with open(out_path, 'w', encoding='utf-8') as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    print(f'\n완료! 저장: {out_path}')
    print(f'  성공: {len(results) - errors}개  /  오류: {errors}개')

    # 샘플 출력
    print('\n── 샘플 5개 ──')
    for r in results[:5]:
        print(f'  입력: {r["pwa_clean"]}')
        print(f'  정답: {r["reference"]}')
        print(f'  예측: {r["prediction"]}')
        print()


if __name__ == '__main__':
    main()