# Snapshot da Pipeline (2026-02-10)

Este documento registra o estado da pipeline no momento em que o fluxo foi validado com:
- LLM via Ollama (`llama3.1`)
- Vídeo gerado com áudio
- TTS gerado com texto completo (hook + caption + cta)

## Objetivo
Permitir reversão/reconstrução do estado atual da pipeline usando esta documentação.

## Status Validado
- Pipeline executada com sucesso
- `caption.txt` sem caracteres estranhos
- `voiceover.wav` gerado
- `video.mp4` contém áudio AAC
- `content/ready_to_post/POSTING_QUEUE.csv` gerado

## Configuração Usada no Teste
### LLM (Ollama)
- Provider: `ollama`
- Base URL: `http://127.0.0.1:11434`
- Model: `llama3.1`

### TTS (Piper)
- `TTS_ENABLED=1`
- `PIPER_MODEL=models/piper/voices/pt_BR-faber-medium/pt_BR-faber-medium.onnx`
- `PIPER_CONFIG=models/piper/voices/pt_BR-faber-medium/pt_BR-faber-medium.onnx.json`

### Execução (com variáveis)
Comandos executados para validação completa:
```bash
rm -rf content/generated/* content/ready_to_post

ollama pull llama3.1

PATH=".venv/bin:$PATH" \
PY_BIN=.venv/bin/python \
LLM_PROVIDER=ollama \
LLM_BASE_URL=http://127.0.0.1:11434 \
LLM_MODEL=llama3.1 \
LLM_TIMEOUT_S=300 \
TTS_ENABLED=1 \
PIPER_MODEL="models/piper/voices/pt_BR-faber-medium/pt_BR-faber-medium.onnx" \
PIPER_CONFIG="models/piper/voices/pt_BR-faber-medium/pt_BR-faber-medium.onnx.json" \
bash scripts/run_pipeline.sh \
  --products data/products.csv \
  --assets content/raw \
  --slots data/slots.json \
  --prompt prompts/instagram_reels.txt
```

## Checklist de Pré-requisitos
- [ ] Ubuntu/Linux headless com acesso local
- [ ] `ffmpeg` e `ffprobe` instalados
- [ ] Python 3.10+ disponível
- [ ] `.venv` criada e dependências instaladas (`requirements.txt`)
- [ ] Ollama instalado e rodando em `127.0.0.1:11434`
- [ ] Modelo Ollama `llama3.1` baixado
- [ ] Piper TTS instalado no venv (`piper-tts`)
- [ ] Modelos Piper disponíveis em `models/piper/voices/pt_BR-faber-medium/`
- [ ] `data/products.csv` preenchido
- [ ] `data/slots.json` válido
- [ ] Assets em `content/raw` com nomes compatíveis com `id` do produto

## Procedimento Completo de Execução
### 1) Ativar ambiente virtual
```bash
. .venv/bin/activate
```

### 2) Verificar dependências
```bash
bash scripts/doctor.sh
```

### 3) Limpar artefatos antigos
```bash
rm -rf content/generated/* content/ready_to_post
```

### 4) Garantir modelo Ollama
```bash
ollama pull llama3.1
```

### 5) Executar pipeline (com TTS completo)
```bash
PATH=".venv/bin:$PATH" \
PY_BIN=.venv/bin/python \
LLM_PROVIDER=ollama \
LLM_BASE_URL=http://127.0.0.1:11434 \
LLM_MODEL=llama3.1 \
LLM_TIMEOUT_S=300 \
TTS_ENABLED=1 \
PIPER_MODEL="models/piper/voices/pt_BR-faber-medium/pt_BR-faber-medium.onnx" \
PIPER_CONFIG="models/piper/voices/pt_BR-faber-medium/pt_BR-faber-medium.onnx.json" \
bash scripts/run_pipeline.sh \
  --products data/products.csv \
  --assets content/raw \
  --slots data/slots.json \
  --prompt prompts/instagram_reels.txt
```

### 6) Verificar saída
```bash
ls -l content/ready_to_post/POSTING_QUEUE.csv
ls -l content/generated/p001/video.mp4 content/generated/p001/voiceover.wav
```

## Principais Comandos
- Verificar saúde do ambiente: `bash scripts/doctor.sh`
- Executar pipeline completa: `bash scripts/run_pipeline.sh ...`
- Regerar somente texto: `python scripts/generate_content.py ...`
- Regerar somente vídeo: `python scripts/generate_video.py ...`
- Regerar fila: `python scripts/schedule_queue.py ...`

## Ajustes Técnicos Aplicados
### 1) Sanitização de texto
Objetivo: remover caracteres de controle e normalizar Unicode para reduzir ruído no TTS e nos overlays.

Arquivos:
- `agents/content_agent.py`
  - `sanitize_text()`
  - Aplicado em `hook`, `caption`, `cta`, `on_screen_text`, `video_script`
- `scripts/generate_video.py`
  - `sanitize_text()` aplicado antes do TTS

### 2) TTS com texto completo
Objetivo: garantir que o TTS inclua `hook + caption + cta`.

Arquivo:
- `scripts/generate_video.py`
  - `--tts-from` default mudou para `hook_caption`

### 3) Timeout de LLM ajustável
Objetivo: evitar timeouts em respostas mais lentas.

Arquivo:
- `scripts/generate_content.py`
  - `LLM_TIMEOUT_S` (default 180)

## Arquivos Relevantes Gerados
Exemplo (produto `p001`):
- `content/generated/p001/caption.json`
- `content/generated/p001/caption.txt`
- `content/generated/p001/hashtags.txt`
- `content/generated/p001/voiceover.txt`
- `content/generated/p001/voiceover.wav`
- `content/generated/p001/video.mp4`
- `content/ready_to_post/POSTING_QUEUE.csv`

## Verificações Rápidas
### Verificar áudio no vídeo
```bash
ffprobe -v error -show_entries stream=index,codec_type,codec_name -of default=nw=1 content/generated/p001/video.mp4
```
Esperado: `codec_type=audio` e `codec_name=aac`.

### Verificar TTS completo
```bash
cat content/generated/p001/voiceover.txt
```
Esperado: texto contínuo contendo hook + caption + cta.

## Como Reverter para Este Ponto
- Reaplique as mudanças listadas em “Ajustes Técnicos Aplicados”.
- Garanta que `ollama` esteja instalado e com `llama3.1` baixado.
- Garanta que o Piper esteja instalado e os modelos estejam em `models/piper/voices/...`.
- Execute os comandos da seção “Execução”.

## Observações
- O conteúdo textual ainda depende da qualidade do LLM. Para textos melhores, ajustar o prompt ou o modelo.
- `LLM_DISABLE_SYSTEM=1` é necessário apenas para LM Studio com modelos que não aceitam role `system`.
