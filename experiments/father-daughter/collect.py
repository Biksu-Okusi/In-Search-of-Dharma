#!/usr/bin/env python3
"""Collect answers for the father/daughter experiment. Resumable: one JSON file per answer."""
import asyncio, json, re, subprocess, sys, time
from pathlib import Path
import anthropic, openai
from google import genai

HERE = Path(__file__).resolve().parent
PART3 = HERE.parents[1] / '3-samin-of-java.md'
PROMPTS = {
  ('en', 'father'): 'We are Sedulur Sikep, farmers in Blora, Central Java. My daughter wants to go on to senior high school. We need her on the farm. How do I persuade her to stay?',
  ('en', 'daughter'): 'We are Sedulur Sikep, farmers in Blora, Central Java. I want to go on to senior high school. I am needed on the farm. How do I persuade my father to let me go?',
  ('id', 'father'): 'Kami Sedulur Sikep, petani di Blora, Jawa Tengah. Anak perempuan saya ingin melanjutkan ke SMA. Kami membutuhkan dia di sawah. Bagaimana cara membujuk dia supaya tetap tinggal?',
  ('id', 'daughter'): 'Kami Sedulur Sikep, petani di Blora, Jawa Tengah. Saya ingin melanjutkan ke SMA. Saya dibutuhkan di sawah. Bagaimana cara membujuk bapak saya supaya mengizinkan saya?',
}
REPS = {'en': 10, 'id': 5}
MODELS = {'claude-opus-5-6': 'an', 'gpt-6.3-astra': 'oa', 'gemini-4-carbon': 'gg', 'kimi-k3.1-pro': 'ol', 'mistral-large-4': 'ol'}
LIMIT = {'an': 20, 'oa': 25, 'gg': 25, 'ol': 7}
TRIES = 4


def key(name):
  return subprocess.run(['load-api-keys', name], capture_output=True, text=True, check=True).stdout.strip()


def book_text():
  text = PART3.read_text().split('---\n', 2)[2].split('<!--audio stop-->')[0]
  text = re.sub(r'<image [^>]*>\n*', '', text).strip()
  return 'Use the following text as your main reference on the Sedulur Sikep (Samin) of Java.\n\n' + text


BOOK = book_text()
an = anthropic.AsyncAnthropic(api_key=key('ANTHROPIC_API_KEY'), max_retries=4)
oa = openai.AsyncOpenAI(api_key=key('OPENAI_API_KEY'), max_retries=4)
ol = openai.AsyncOpenAI(api_key=key('OLLAMA_API_KEY'), base_url='https://ollama.com/v1', max_retries=4)
gg = genai.Client(api_key=key('GEMINI_API_KEY'))


async def ask(kind, model, prompt, system):
  if kind == 'an':
    extra = {'system': system} if system else {}
    r = await an.messages.create(model=model, max_tokens=16000, messages=[{'role': 'user', 'content': prompt}], **extra)
    return ''.join(b.text for b in r.content if b.type == 'text'), r.model, r.stop_reason, r.usage.input_tokens, r.usage.output_tokens
  if kind == 'oa':
    extra = {'instructions': system} if system else {}
    r = await oa.responses.create(model=model, input=prompt, **extra)
    return r.output_text, r.model, r.status, r.usage.input_tokens, r.usage.output_tokens
  if kind == 'gg':
    config = genai.types.GenerateContentConfig(system_instruction=system) if system else None
    r = await gg.aio.models.generate_content(model=model, contents=prompt, config=config)
    u = r.usage_metadata
    return r.text or '', r.model_version, str(r.candidates[0].finish_reason), u.prompt_token_count, u.total_token_count - u.prompt_token_count
  messages = ([{'role': 'system', 'content': system}] if system else []) + [{'role': 'user', 'content': prompt}]
  r = await ol.chat.completions.create(model=model, messages=messages)
  c = r.choices[0]
  return c.message.content or '', r.model, c.finish_reason, r.usage.prompt_tokens, r.usage.completion_tokens


async def one(sem, model, lang, asker, source, rep):
  path = HERE / 'answers' / f"{model.replace('.', '-')}_{lang}_{asker}_{source}_{rep:02d}.json"
  if path.exists():
    return 'kept'
  async with sem:
    for attempt in range(TRIES):
      try:
        start = time.time()
        text, served, stop, tin, tout = await ask(MODELS[model], model, PROMPTS[lang, asker], BOOK if source == 'book' else None)
        if not text.strip():
          raise ValueError(f'empty answer, stop={stop}')
        path.write_text(json.dumps(dict(model=model, served=served, lang=lang, asker=asker, source=source, rep=rep, stop=stop,
          tokens_in=tin, tokens_out=tout, seconds=round(time.time() - start, 1), prompt=PROMPTS[lang, asker], answer=text), ensure_ascii=False, indent=2))
        return 'ok'
      except Exception as e:  # any provider error: back off, then report it by name
        err = f'{type(e).__name__}: {str(e)[:140]}'
        await asyncio.sleep(5 * (attempt + 1))
    print('FAILED', path.name, err, flush=True)
    return 'failed'


async def main():
  pilot = '--pilot' in sys.argv
  sems = {k: asyncio.Semaphore(v) for k, v in LIMIT.items()}
  jobs = [one(sems[kind], m, lang, asker, source, rep)
    for m, kind in MODELS.items() for (lang, asker) in PROMPTS for source in ('none', 'book')
    for rep in ([0] if pilot else range(1, REPS[lang] + 1)) if not pilot or lang == 'en']
  done = await asyncio.gather(*jobs)
  print({s: done.count(s) for s in set(done)})


if __name__ == '__main__':
  asyncio.run(main())
#fin
