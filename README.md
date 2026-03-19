# Sistema de Tratamento de Cidades com Base Oficial do IBGE

Aplicacao web full stack para receber um arquivo Excel com cidades brasileiras e devolver outro Excel com dados padronizados, validados e sem duplicidade.

A base oficial utilizada para validacao e padronizacao e sempre a do IBGE.

## Funcionalidades

- Upload de arquivo `.xlsx`
- Normalizacao de entradas (espacos, caixa, separadores e formato)
- Separacao de cidade e UF
- Correcao inteligente com fuzzy matching (RapidFuzz)
- Validacao por UF com base oficial do IBGE
- Remocao de duplicidades apos padronizacao
- Exportacao de novo Excel com 3 abas:
  - `cidades_validas`
  - `cidades_corrigidas`
  - `cidades_removidas`
- Barra de progresso de upload e processamento
- Suporte para arquivos grandes (10k+ linhas)

## Estrutura

- `backend/`: API FastAPI e motor de processamento
- `frontend/`: interface web (HTML, CSS, JS)
- `data/`: base local de municipios do IBGE (`municipios_ibge.json`)
- `examples/`: exemplos de entrada e saida
- `requirements.txt`: dependencias Python

## Requisitos

- Python 3.12 (recomendado)

## Execucao

1. Instale as dependencias:

```bash
pip install -r requirements.txt
```

2. Rode a API:

```bash
uvicorn backend.main:app --reload
```

3. Abra no navegador:

```text
http://127.0.0.1:8000
```

## Fonte oficial do IBGE

A aplicacao utiliza a API oficial:

- https://servicodados.ibge.gov.br/api/v1/localidades/municipios

Comportamento:

- Se `data/municipios_ibge.json` existir e estiver preenchido, ele e usado.
- Se nao existir, a aplicacao baixa da API oficial do IBGE e salva localmente.

Para atualizar manualmente a base local:

```bash
python -m backend.scripts.update_ibge_data
```

## Formato esperado de entrada

A planilha deve ter pelo menos uma coluna com cidade no formato livre, por exemplo:

- `Sao Paulo-SP`
- `sao paulo sp`
- `Sao paolo-SP`
- `sãopaulo-sp`
- `JuazeirodoNorte-CE`

A API tenta identificar automaticamente a coluna de cidade por nome (`cidade` ou `municipio`).
Se nao encontrar, usa a primeira coluna da planilha.

## Regras de processamento

1. Limpa espacos e separadores
2. Separa cidade e UF
3. Valida UF
4. Busca correspondencia oficial no IBGE por UF
5. Aplica fuzzy matching quando necessario
6. Descarta linhas sem correspondencia confiavel
7. Remove duplicadas apos padronizar
8. Gera Excel final

## Exemplo de entrada e saida

Arquivos de exemplo:

- Entrada: `examples/exemplo_entrada.csv`
- Saida: `examples/exemplo_saida.csv`

Exemplo de transformacoes:

- `Sao paolo-SP` -> `Sao Paulo-SP`
- `sãopaulo-sp` -> `Sao Paulo-SP`
- `JuazeirodoNorte-CE` -> `Juazeiro do Norte-CE`
- `Cidade Inexistente-CE` -> removida

## Endpoints

- `GET /` -> interface web
- `POST /api/process` -> inicia processamento do arquivo
- `GET /api/jobs/{job_id}` -> status e progresso
- `GET /api/jobs/{job_id}/download` -> baixa arquivo final
- `GET /api/health` -> healthcheck

## Observacoes tecnicas

- A padronizacao final usa o nome oficial do municipio no IBGE + `-` + UF.
- Duplicidade e avaliada apos padronizacao (ex.: variacoes de escrita viram a mesma cidade).
- O processamento foi desenhado para lidar com milhares de linhas sem travar a interface.
