# Documentação Técnica — `src/ml` e `src/scripts`

---

## Visão Geral do Fluxo

```
yfinance ──► preprocess.py ──► train.py ──► evaluate.py
                (dados)          (modelo)      (métricas)
                   │                │              │
                   └────────────────┴──────────────┘
                              pipeline.py
                         (orquestra no SageMaker)
                              │
                         run_pipeline.py
                         (aciona via CLI)
                              │
                         deploy_model.py
                         (aprova + publica endpoint)
                              │
                         create_baseline.py
                         (configura Model Monitor)
```

---

## `src/ml/` — Módulos de Machine Learning

### `hyperparameters.py` — Configuração dos Hiperparâmetros

**Propósito:** Define o dataclass `HyperParameters` que centraliza todos os parâmetros tuláveis do modelo.

| Parâmetro       | Padrão | Descrição                                       |
|-----------------|--------|-------------------------------------------------|
| `units`         | 64     | Neurônios por camada LSTM                       |
| `layers`        | 2      | Número de camadas LSTM empilhadas               |
| `dropout`       | 0.2    | Taxa de dropout (regularização)                 |
| `learning_rate` | 0.001  | Taxa de aprendizado do Adam                     |
| `epochs`        | 50     | Épocas de treinamento                           |
| `batch_size`    | 32     | Tamanho do mini-batch                           |
| `lookback`      | 60     | Janela temporal de entrada (60 dias anteriores) |
| `horizon`       | 1      | Passos à frente para prever (1 dia)             |

**Ponto importante:** o `from_dict()` aceita `dict[str, str]` porque o SageMaker passa todos os hiperparâmetros como
strings no job de treinamento — por isso há o cast explícito (`int(...)`, `float(...)`).

---

### `model.py` — Arquitetura LSTM

**Propósito:** Constrói e compila o modelo LSTM usando a API funcional do Keras.

**Arquitetura produzida (com defaults):**

```
Input(shape=(60, 1))
  └─► LSTM(64, return_sequences=True)
        └─► Dropout(0.2)
              └─► LSTM(64, return_sequences=False)
                    └─► Dropout(0.2)
                          └─► Dense(1)          ← previsão do próximo fechamento
```

**Detalhe técnico:** a flag `return_sequences=(i < hp.layers - 1)` garante que todas as camadas LSTM, exceto a última,
passem a sequência completa para a próxima camada. A última retorna só o vetor final (necessário para conectar ao
`Dense`).

**Compilação:** otimizador Adam + loss MSE + métrica MAE.

---

### `preprocess.py` — Pré-processamento dos Dados

**Propósito:** Baixa os preços históricos, normaliza, cria janelas deslizantes e salva os splits prontos para o
treinamento.

**Fluxo interno (`run_preprocess`):**

1. **Download:** `yfinance.download(ticker, start, end)` — retorna um DataFrame com OHLCV diário.
2. **Extração:** coluna `Close` como lista de floats.
3. **Normalização:** `MinMaxScaler(0, 1)` — escala todos os valores para [0, 1]. O scaler é ajustado (`fit`) no conjunto
   completo antes da divisão e salvo em `scaler.joblib` para reutilização na inferência.
4. **Janelas deslizantes (`make_windows`):**
    - Para cada posição `i`: `X[i] = série[i : i+lookback]`, `y[i] = série[i+lookback+horizon-1]`
    - Com `lookback=60` e `horizon=1`: os últimos 60 dias preveem o dia seguinte.
5. **Divisão temporal (`temporal_split`):**
    - **80% train / 10% val / 10% test** — divisão cronológica, sem embaralhamento (fundamental para séries temporais).
6. **Saída:** arquivos `train/X.npy`, `train/y.npy`, `val/X.npy`, `val/y.npy`, `test/X.npy`, `test/y.npy` +
   `scaler.joblib`.

**Por que MinMaxScaler?** LSTMs são sensíveis à escala dos dados. Normalizar para [0,1] estabiliza o gradiente durante o
treinamento.

---

### `train.py` — Treinamento do Modelo

**Propósito:** Carrega os dados pré-processados, instancia o modelo e executa o treinamento.

**Fluxo interno (`run_train`):**

1. Parseia hiperparâmetros via `HyperParameters.from_dict(hp_dict)`.
2. Carrega `X_train`, `y_train`, `X_val`, `y_val` dos `.npy`.
3. Redimensiona `X` para shape `(amostras, lookback, 1)` — formato esperado pela LSTM (batch, timesteps, features).
4. Chama `build_lstm_model(hp)` e executa `model.fit(...)` com validation data.
5. Salva o modelo em `model.keras` (formato nativo do Keras 3).
6. Copia `scaler.joblib` e `inference.py` para o `model_dir` — esses três arquivos formam o artefato completo que vai
   para o S3 e depois para o endpoint.

**Por que copiar o `inference.py`?** O SageMaker TensorFlow container precisa encontrar os handlers (`model_fn`,
`input_fn`, etc.) junto com o modelo no diretório de artefatos.

---

### `evaluate.py` — Avaliação do Modelo

**Propósito:** Calcula as métricas de qualidade sobre o conjunto de teste e persiste o resultado como JSON para o
SageMaker Pipelines ler.

**Métricas implementadas (no espaço normalizado):**

| Métrica | Fórmula                          | Significado            |
|---------|----------------------------------|------------------------|
| MAE     | `mean(                           | y_true - y_pred        |)` | Erro médio absoluto |
| RMSE    | `sqrt(mean((y_true - y_pred)²))` | Penaliza erros grandes |
| MAPE    | `mean(                           | y_true - y_pred        | / y_true) × 100` | Erro percentual (usado como gate) |

**Saída:** `evaluation.json` com estrutura `{"metrics": {"mae": ..., "rmse": ..., "mape": ...}}`.

**Integração com o pipeline:** o SageMaker lê esse arquivo via `PropertyFile` e o `CheckMetrics` usa
`JsonGet("metrics.mape")` para decidir se o modelo entra no Model Registry.

---

### `inference.py` — Handlers de Inferência SageMaker

**Propósito:** Implementa o contrato de inferência do SageMaker TensorFlow Serving — quatro funções obrigatórias que o
container chama em sequência a cada requisição.

| Função                                | Entrada            | Saída             | O que faz                                                                            |
|---------------------------------------|--------------------|-------------------|--------------------------------------------------------------------------------------|
| `model_fn(model_dir)`                 | path do artefato   | `(model, scaler)` | Carrega o `.keras` e o `.joblib` na memória — executado **uma vez** na inicialização |
| `input_fn(body, content_type)`        | JSON string        | lista de janelas  | Parseia `{"instances": [[...], ...]}`                                                |
| `predict_fn(instances, model_scaler)` | janelas brutas     | predições         | Escala → reshape → predict → inverse_transform                                       |
| `output_fn(predictions, accept)`      | lista de predições | JSON string       | Serializa `{"predictions": [[...], ...]}`                                            |

**Fluxo de uma requisição:**

```
POST /invocations  body: {"instances": [[p1, p2, ..., p60]]}
    │
    ├─► input_fn   → extrai lista de janelas
    ├─► predict_fn → scaler.transform → reshape (1,60,1) → model.predict → scaler.inverse_transform
    └─► output_fn  → {"predictions": [[valor_real_em_reais]]}
```

**Ponto chave:** o `predict_fn` aplica `scaler.transform` nos dados de entrada (que chegam em reais, não normalizados) e
depois `scaler.inverse_transform` na saída — garantindo que a resposta está na escala original (preço em reais).

---

### `pipeline.py` — Pipeline SageMaker

**Propósito:** Monta e registra o grafo de execução completo no SageMaker Pipelines.

**Configuração (`PipelineConfig`):**

| Campo                      | Padrão                      | Descrição                          |
|----------------------------|-----------------------------|------------------------------------|
| `pipeline_name`            | `challenge-4-lstm-pipeline` | Nome no SageMaker                  |
| `ticker`                   | `PETR4.SA`                  | Ação alvo                          |
| `lookback`                 | 60                          | Janela temporal                    |
| `mape_threshold`           | 10.0                        | Gate de qualidade (MAPE ≤ 10%)     |
| `instance_type_processing` | `ml.t3.medium`              | Instância para preprocess/evaluate |
| `instance_type_training`   | `ml.m5.large`               | Instância para treinamento         |

**Grafo de steps:**

```
Preprocess ──► TrainLSTM ──► Evaluate ──► CheckMetrics
                                              │
                                    MAPE ≤ 10% ?
                                    ├── Sim ──► RegisterModel (PendingManualApproval)
                                    └── Não ──► (pipeline termina sem registrar)
```

**Detalhes de cada step:**

1. **`Preprocess`** — `SKLearnProcessor` executa `preprocess.py` e grava os `.npy` no S3 em
   `s3://{bucket}/challenge-4/data`.

2. **`TrainLSTM`** — `TensorFlow` estimator (framework 2.13) lê os dados do S3 via referência dinâmica (
   `preprocess_step.properties...`), treina e salva o artefato em `s3://{bucket}/challenge-4/model`.

3. **`Evaluate`** — `SKLearnProcessor` recebe o artefato do modelo e os dados de teste via referências dinâmicas, gera
   `evaluation.json` e o registra como `PropertyFile`.

4. **`CheckMetrics`** — `ConditionStep` com `ConditionLessThanOrEqualTo`: lê `metrics.mape` via `JsonGet` e decide se
   executa o `RegisterModel`.

5. **`RegisterModel`** — `ModelStep` registra o modelo no Model Registry com status `PendingManualApproval` — aprovação
   manual é necessária antes do deploy.

**`pipeline.upsert()`** — cria ou atualiza o pipeline no SageMaker sem iniciar execução. **`pipeline.start()`** —
dispara uma execução.

---

## `src/scripts/` — Scripts Operacionais

### `run_pipeline.py` — Acionar o Pipeline

**Propósito:** CLI que constrói, registra e dispara uma execução do SageMaker Pipeline.

**Como funciona:**

1. Aceita args de CLI ou um arquivo `--config` JSON (CLI tem precedência sobre o JSON).
2. Variáveis de ambiente suportadas: `SAGEMAKER_ROLE_ARN`, `SAGEMAKER_BUCKET`, `AWS_REGION`.
3. Constrói a config via `PipelineConfig.from_dict()`.
4. Chama `build_pipeline(cfg)` → `pipeline.upsert()` → `pipeline.start()`.
5. Com `--wait`: bloqueia até a execução terminar (útil em CI/CD).

**Exemplo de uso:**

```bash
python -m scripts.run_pipeline \
  --role-arn arn:aws:iam::123456789:role/SageMakerRole \
  --bucket meu-bucket-ml \
  --ticker PETR4.SA \
  --mape-threshold 10.0 \
  --wait
```

---

### `deploy_model.py` — Aprovar e Implantar o Modelo

**Propósito:** Pega o pacote de modelo mais recente em `PendingManualApproval`, aprova e cria/atualiza o SageMaker
Endpoint.

**Fluxo (`main`):**

1. **`get_latest_pending_package`** — lista pacotes do Model Registry filtrados por `PendingManualApproval`, ordena por
   data de criação (mais recente primeiro), retorna o ARN.
2. **`approve_package`** — `update_model_package(ModelApprovalStatus="Approved")`.
3. **`update_endpoint`** — cria um `Model` + `EndpointConfig` com timestamp no nome (para unicidade), depois:
    - Se o endpoint já existe → `update_endpoint` (atualização sem downtime).
    - Se não existe → `create_endpoint`.

**Por que usar timestamp no nome?** O SageMaker não permite reutilizar nomes de `EndpointConfig` — o timestamp garante
unicidade a cada deploy.

**Flag `--skip-update`:** aprova o pacote sem atualizar o endpoint (útil para aprovação manual separada do deploy).

---

### `create_baseline.py` — Baseline do Model Monitor

**Propósito:** Submete um job de baseline para o SageMaker Model Monitor, que analisa um dataset de referência (CSV) e
gera as estatísticas e restrições usadas para detectar drift em produção.

**Fluxo:**

1. Cria um `DefaultModelMonitor` com as configurações de instância e role.
2. Chama `monitor.suggest_baseline()` apontando para o dataset CSV no S3.
3. O SageMaker executa uma análise estatística e grava em `output_uri`:
    - `statistics.json` — distribuições e estatísticas descritivas de cada feature.
    - `constraints.json` — limites aceitáveis (gerados automaticamente).

**Por que isso é importante?** Após o baseline, o Model Monitor compara cada batch de dados de produção contra essas
estatísticas — alertando quando os dados de entrada divergem do padrão visto no treinamento (data drift).

---

## Resumo Visual

```
┌─────────────────────────────────────────────────────────────────┐
│                     SageMaker Pipeline                          │
│                                                                 │
│  preprocess.py     train.py        evaluate.py                  │
│  ┌──────────┐    ┌──────────┐    ┌──────────┐    ┌──────────┐  │
│  │ Download │───►│  LSTM    │───►│  MAE     │───►│  MAPE    │  │
│  │ yfinance │    │ 2 layers │    │  RMSE    │    │  ≤ 10%?  │  │
│  │ MinMax   │    │ 64 units │    │  MAPE    │    │  ↓  Yes  │  │
│  │ Windows  │    │ Dropout  │    │  → JSON  │    │ Registry │  │
│  └──────────┘    └──────────┘    └──────────┘    └──────────┘  │
└─────────────────────────────────────────────────────────────────┘
         ▲                                              │
  run_pipeline.py                                       │
  (aciona via CLI)                              deploy_model.py
                                               (aprova + endpoint)
                                                       │
                                              create_baseline.py
                                              (Model Monitor baseline)
```
