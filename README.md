# Dashboard de volumetria de atendimentos (Python + Dash)

Análise de volume (por dia, semana, hora, canal, motivo, atendente, cliente), picos, capacidade/fila e previsão a partir do export de atendimentos do Opa.

## Rodar na sua máquina

Pré-requisito: Python 3.10+.

```powershell
cd volumetria-dash
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python app.py
```

Abra http://127.0.0.1:8050. Ou dê duplo clique em `iniciar.bat` (cria o ambiente na primeira vez).

## Trocar a base

Substitua `data/atendimentos.csv` pelo novo export (mesmas colunas) ou aponte outro arquivo:

```powershell
$env:CSV_PATH = "C:\caminho\Atendimentos.csv"; .venv\Scripts\python app.py
```

O dia mais recente é tratado como parcial automaticamente se o último registro for antes das 22h.

## Abas

Visão geral · Dia da semana · Intrahora · Picos · Canais e origem · Motivos · Análise de um dia · Capacidade e fila · Atendentes · Clientes e recorrência · Previsão · Qualidade dos dados · Dados/exportar (CSV).

Filtros globais: período, canal, quem abriu (cliente/atendente) e tratamento das médias (excluir dia parcial, dias atípicos e feriados).

## Regras de cálculo

- Volume = atendimentos abertos (`Aberto em`).
- Dia atípico = acima da mediana do mesmo dia da semana em mais de 3,5 desvios robustos (MAD) e ≥ 1,5× a mediana. Ajuste `Z_MIN`/`RAZAO_MIN` em `analytics.py`.
- Feriados: lista `FERIADOS` em `analytics.py` (inclua os municipais).
- "Fim de semana vs útil": razão das médias diárias com IC95% por bootstrap.
- Simultâneos: atendimentos entre abertura e encerramento (teto de 4 h), minuto a minuto.
- Atendentes necessários = ⌈simultâneos no percentil escolhido ÷ capacidade por atendente⌉ (parâmetro na tela).
- Motivo = último motivo registrado.
- Previsão = mediana/P80 dos últimos 4 mesmos dias da semana (sem atípicos/feriados).

## Publicar

`app.py` expõe `server` (WSGI) e há `Procfile` (`gunicorn app:server`). Em Render/Railway/Fly: comando de build `pip install -r requirements.txt`, start `gunicorn app:server`.

Atenção: o CSV tem nomes e telefones de clientes. O dashboard só mostra agregados, mas **não** coloque o CSV em repositório público (`data/*.csv` está no `.gitignore`). Em produção, envie o arquivo por volume/variável `CSV_PATH` e coloque o app atrás de login (por exemplo, proxy com autenticação).

## Arquivos

- `analytics.py` carga e cálculos (sem Dash, reutilizável em notebook)
- `figures.py` gráficos Plotly
- `app.py` layout e callbacks
- `assets/style.css` estilo
