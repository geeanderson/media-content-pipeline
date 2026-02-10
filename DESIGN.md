# DESIGN.md

## Visão geral
Pipeline local para geração de conteúdo orgânico
com separação clara entre texto, mídia e fila.

Nada neste projeto posta conteúdo automaticamente.

## Arquitetura
products.csv + assets
↓
content_agent (LLM)
↓
media_agent (FFmpeg)
↓
scheduler_agent
↓
content/ready_to_post

## Módulos
### content_agent
- Gera:
  - hook
  - caption
  - CTA
  - hashtags
- Saída estruturada (JSON validado)

### media_agent
- Gera vídeos verticais:
  - 1080x1920
  - 6–15s
- Usa templates declarativos
- Nunca falha silenciosamente

### scheduler_agent
- Organiza por data/horário
- Nunca reordena conteúdo já aprovado
- Gera fila legível (CSV/HTML)

## Princípios de design
- Determinismo > criatividade
- Segurança > conveniência
- Clareza > automação agressiva
- Batch-first (execução em lote)

## Pontos críticos
- Output do LLM deve ser validado
- FFmpeg precisa escaping robusto
- Reexecuções não podem sobrescrever dados válidos

