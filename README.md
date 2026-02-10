# Pipeline local para criacao e agendamento manual (Meta Business Suite)

Objetivo: gerar em lote (local) legendas + hashtags via LLM local (Ollama ou LM Studio) e videos curtos (FFmpeg), organizando uma fila para upload/agendamento manual no Meta Business Suite.

Regras:
- Sem Selenium/Playwright.
- Sem APIs privadas de Instagram/Facebook.
- Sem auto-post. O maximo de automacao termina em "pronto para postar".

## Requisitos (Ubuntu 24.04 / Linux)
- Python 3.10+
- FFmpeg
- (Opcional) cron ou n8n self-hosted
- Um servidor LLM local:
  - Ollama: http://127.0.0.1:11434
  - LM Studio (OpenAI-compatible): http://127.0.0.1:1234

Instalar dependencias de sistema (Ubuntu 24.04):
```bash
sudo bash scripts/install_deps_ubuntu.sh
```

## LLM local (verificar / instalar)
Verificar se Ollama/LM Studio estao instalados e com endpoint local ativo:
```bash
bash scripts/check_llm.sh
```

### Ollama (recomendado para headless)
Instalar e forcar bind localhost-only:
```bash
sudo bash scripts/install_ollama_ubuntu.sh
```

### LM Studio
A instalacao do LM Studio no Linux normalmente envolve download e execucao do aplicativo (GUI) e habilitar o "Local Server" (OpenAI-compatible) em `127.0.0.1:1234`.

Se voce habilitar autenticacao no servidor do LM Studio, exporte um token:
- `LM_API_TOKEN=...` (ou `LLM_API_KEY=...`)

O pipeline suporta esse token via header `Authorization: Bearer ...`.

## Estrutura
- content/raw: assets (imagens/videos) de produtos
- content/generated/<job_id>: artefatos por post
- content/ready_to_post: fila organizada por data/horario

## Configuracao (env vars)
Exemplos:
- LLM_PROVIDER=ollama | lmstudio
- LLM_BASE_URL=http://127.0.0.1:11434 (ollama) ou http://127.0.0.1:1234 (lmstudio)
- LLM_MODEL=llama3.1
- BRAND_NAME="Minha Marca"
- OUTPUT_LANG=pt-BR

## Rodar (Ubuntu/Linux)
```bash
cd automacao-post
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# checagens rapidas (ffmpeg, python, endpoint do LLM)
bash scripts/doctor.sh

# (Opcional) trilha de audio local para os videos gerados a partir de imagem
# Exemplo:
# export AUDIO_FILE="/caminho/para/musica.mp3"
#
# (Opcional) TTS local (Piper) + som ambiente sintetico (quando nao houver AUDIO_FILE)
# Instalar e baixar voz pt-BR:
# bash scripts/install_piper_ubuntu.sh
# Ativar:
# export TTS_ENABLED=1
# export PIPER_MODEL="models/piper/voices/pt_BR-faber-medium/pt_BR-faber-medium.onnx"
# export PIPER_CONFIG="models/piper/voices/pt_BR-faber-medium/pt_BR-faber-medium.onnx.json"
# (Opcional) escolher texto da voz: hook|caption|hook_caption
# export TTS_FROM=hook_caption
#
# gerar tudo (conteudo + video + fila)
bash scripts/run_pipeline.sh --products data/products.csv --assets content/raw --slots data/slots.json
```

## Orquestracao (cron)
1. (Recomendado) Crie um `.env` no root do projeto a partir de `.env.example`.
2. Garanta que o LLM local esteja rodando (Ollama ou LM Studio).
3. Use o wrapper `scripts/run_scheduled.sh` (carrega `.env` sem `source`, por parsing seguro).

Exemplo: veja `orchestration/cron.example` e ajuste `/ABS/PATH/automacao-post`.

Observacao: cron nao faz upload nem agendamento. Ele so atualiza `content/generated/` e `content/ready_to_post/`.

## Orquestracao (n8n self-hosted)
O workflow sugerido e: `Cron` -> `Execute Command` chamando `scripts/run_scheduled.sh`.

Arquivos:
- `orchestration/n8n/workflow.json` (importe no n8n e ajuste o `cwd` para o caminho real)
- `orchestration/n8n/docker-compose.yml` (exemplo para subir n8n local via Docker; ajuste o bind mount `/ABS/PATH/automacao-post`)

Importante:
- O n8n aqui so executa comandos locais. Nenhuma integracao com Meta/Instagram/Facebook.
- Mantenha `workflow.json` como `active=false` ate validar o caminho e logs.

## Agendamento (manual)
1. Abra o Meta Business Suite (web).
2. Para cada item em content/ready_to_post/...:
   - faca upload do video.mp4
   - cole a legenda (caption.txt) e hashtags (hashtags.txt)
   - agende no horario desejado

## Notas
- Este projeto nao tenta automatizar login, upload ou clique no Business Suite.
- Ajuste templates de video em scripts/templates/basic_reel.json.
## Nota (Windows -> Linux)
Se voce editar o projeto no Windows e rodar no Ubuntu, mantenha finais de linha LF nos scripts. Este repo inclui .gitattributes para forcar *.sh com LF.
### LM Studio (headless no Ubuntu via llmster)
Se voce quer rodar LM Studio sem GUI no Ubuntu (recomendado para servidor), use o instalador headless:
```bash
sudo bash scripts/install_lmstudio_headless_ubuntu.sh --user $USER --port 1234
```
Opcional (baixar e carregar modelo automaticamente):
```bash
sudo bash scripts/install_lmstudio_headless_ubuntu.sh --user $USER --model openai/gpt-oss-20b --port 1234
```
Depois valide:
```bash
bash scripts/check_llm.sh
```

Nota: a instalacao do LM Studio (GUI) nao e totalmente automatizavel com seguranca via shell. Para GUI, instale o app e ative o "Local Server" manualmente.

