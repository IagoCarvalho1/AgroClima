/**
 * AgroClima 2.0 - Lógica Interativa do Frontend (Dashboard SPA)
 * 
 * Este arquivo JavaScript gerencia:
 * 1. A comunicação assíncrona (Fetch API) com os endpoints do Backend FastAPI (web_api.py).
 * 2. A renderização dinâmica da lista de fazendas na barra lateral.
 * 3. A atualização em tempo real dos cards de indicadores (vento, chuva, temperatura).
 * 4. A criação e atualização dos gráficos interativos utilizando a biblioteca Chart.js.
 * 5. O tratamento visual de estados (loading, erros e ausência de alertas).
 */

// =====================================================================
// Variáveis Globais de Estado
// =====================================================================

// ID da fazenda atualmente selecionada pelo usuário na tela
let activeFarmId = null;

// Cache local com a lista de fazendas retornada pela API
let farmsCache = [];

// Instâncias dos gráficos do Chart.js para permitir destruição e recriação limpa sem sobreposição
let tempChartInstance = null;
let rainChartInstance = null;

// =====================================================================
// 🌉 COMO ESTE JAVASCRIPT CONECTA O HTML AO PYTHON:
//
// 1. CONEXÃO COM O HTML (DOM):
//    As linhas 'document.getElementById("nomeDoId")' abaixo funcionam como
//    "fios" que conectam esta lógica JavaScript com as caixas de texto e números
//    que você desenhou no index.html.
//
// 2. CONEXÃO COM O PYTHON (FETCH API):
//    Mais abaixo, as funções `fetch('/api/farms')` e `fetch('/api/report?farm_id=...')`
//    fazem chamadas HTTP diretas para o nosso servidor em Python (web_api.py).
//    O Python processa os cálculos climáticos no servidor e devolve um JSON.
//    Este JavaScript pega esse JSON e coloca os valores dentro dos elementos HTML!
// =====================================================================

// Overlay de carregamento que escurece a tela enquanto dados são baixados (id="loadingOverlay" no index.html)
const loadingOverlay = document.getElementById('loadingOverlay');

// Container na barra lateral onde os botões das fazendas são inseridos dinamicamente (id="farmList" no index.html)
const farmListEl = document.getElementById('farmList');

// Elementos de texto do cabeçalho da página
const displayFarmName = document.getElementById('displayFarmName');               // Conecta com <h1 id="displayFarmName">
const displayCoordsAndDate = document.getElementById('displayCoordsAndDate');   // Conecta com <p id="displayCoordsAndDate">
const btnRefresh = document.getElementById('btnRefresh');                       // Conecta com <button id="btnRefresh">

// Elementos dos Cards de Métricas Rápidas (Valores numéricos e badges)
const generalStatusBadge = document.getElementById('generalStatusBadge');       // Conecta com <span id="generalStatusBadge">
const generalStatusSub = document.getElementById('generalStatusSub');           // Conecta com <div id="generalStatusSub">
const todayWindValue = document.getElementById('todayWindValue');               // Conecta com <div id="todayWindValue">
const sprayStatusSub = document.getElementById('sprayStatusSub');               // Conecta com <div id="sprayStatusSub">
const todayRainValue = document.getElementById('todayRainValue');               // Conecta com <div id="todayRainValue">
const soilStatusSub = document.getElementById('soilStatusSub');                 // Conecta com <div id="soilStatusSub">
const todayTempValue = document.getElementById('todayTempValue');               // Conecta com <div id="todayTempValue">

// Containers para a lista de alertas e previsão diária
const alertsContainer = document.getElementById('alertsContainer');             // Conecta com <div id="alertsContainer">
const forecastDaysGrid = document.getElementById('forecastDaysGrid');           // Conecta com <div id="forecastDaysGrid">


// =====================================================================
// Funções Utilitárias de Interface
// =====================================================================

/**
 * Controla a exibição da tela de carregamento (Spinner).
 * @param {boolean} show - Se true, exibe o overlay; se false, esconde.
 */
function showLoading(show) {
  loadingOverlay.style.display = show ? 'flex' : 'none';
}

/**
 * Converte data do formato padrão da API (YYYY-MM-DD) para formato legível no Brasil (DD/MM).
 * Exemplo: '2026-09-02' vira '02/09'.
 * @param {string} isoStr - Data no formato YYYY-MM-DD.
 * @returns {string} Data formatada como DD/MM.
 */
function formatDate(isoStr) {
  const parts = isoStr.split('-');
  if (parts.length === 3) {
    return `${parts[2]}/${parts[1]}`;
  }
  return isoStr;
}


// =====================================================================
// 1. Carregamento e Gerenciamento das Fazendas
// =====================================================================

/**
 * Faz a requisição HTTP GET para a rota /api/farms do nosso servidor backend.
 * Recupera a lista de fazendas configuradas e chama a função para desenhar os botões.
 */
async function loadFarms() {
  try {
    const res = await fetch('/api/farms');
    if (!res.ok) throw new Error('Falha ao carregar lista de fazendas da API');

    // Converte a resposta JSON em objeto JavaScript
    farmsCache = await res.json();

    // Desenha os botões na tela
    renderFarmList();

    // Se houver pelo menos uma fazenda, seleciona a primeira automaticamente
    if (farmsCache.length > 0) {
      selectFarm(farmsCache[0].id);
    }
  } catch (err) {
    console.error('Erro ao listar fazendas:', err);
  }
}

/**
 * Cria dinamicamente no HTML os botões de cada propriedade rural dentro da barra lateral.
 */
function renderFarmList() {
  // Limpa o conteúdo anterior para evitar duplicações
  farmListEl.innerHTML = '';

  farmsCache.forEach((farm) => {
    // Cria um elemento <button>
    const btn = document.createElement('button');

    // Aplica a classe 'active' se esta fazenda for a que está selecionada no momento
    btn.className = `farm-btn ${farm.id === activeFarmId ? 'active' : ''}`;

    // Conteúdo interno do botão com nome e coordenadas
    btn.innerHTML = `
      <span class="title">${farm.name}</span>
      <span class="sub">Lat: ${farm.latitude.toFixed(2)}, Lon: ${farm.longitude.toFixed(2)}</span>
    `;

    // Ao clicar no botão, troca a fazenda ativa
    btn.onclick = () => selectFarm(farm.id);

    farmListEl.appendChild(btn);
  });
}

/**
 * Define qual fazenda está ativa e dispara o carregamento do seu relatório.
 * @param {string} farmId - Identificador único da fazenda.
 */
function selectFarm(farmId) {
  activeFarmId = farmId;
  renderFarmList();          // Atualiza o visual dos botões (destaca o botão ativo)
  loadFarmReport(farmId);    // Busca as métricas meteorológicas da fazenda selecionada
}


// =====================================================================
// 2. Requisição do Relatório Agroclimático Completo
// =====================================================================

/**
 * Consulta a rota /api/report?farm_id=... do Backend.
 * @param {string} farmId - ID da fazenda desejada.
 */
async function loadFarmReport(farmId) {
  showLoading(true); // Exibe o spinner de carregamento

  try {
    const res = await fetch(`/api/report?farm_id=${encodeURIComponent(farmId)}`);
    if (!res.ok) {
      const errorData = await res.json();
      throw new Error(errorData.detail || 'Erro ao processar dados meteorológicos');
    }

    const report = await res.json();

    // Renderiza todos os dados recebidos nos componentes do Dashboard
    renderDashboard(report);
  } catch (err) {
    console.error('Erro ao obter relatório:', err);
    alert(`Aviso: ${err.message}`);
  } finally {
    showLoading(false); // Oculta o spinner ao finalizar a requisição
  }
}


// =====================================================================
// 3. Renderização dos Dados no Dashboard
// =====================================================================

/**
 * Distribui as informações do relatório meteorológico pelos cards, gráficos e tabelas.
 * @param {Object} report - Objeto retornado pela API contendo fazenda, previsões e alertas.
 */
function renderDashboard(report) {
  // Atualiza títulos do cabeçalho
  displayFarmName.textContent = report.farm_name;
  displayCoordsAndDate.textContent = `Lat: ${report.latitude.toFixed(4)} | Lon: ${report.longitude.toFixed(4)} • Atualizado em ${report.generated_at_str}`;

  const forecasts = report.forecasts || [];
  const alerts = report.alerts || [];

  if (forecasts.length === 0) return;

  // O primeiro dia da lista representa as condições de "Hoje"
  const today = forecasts[0];
  const todayAlert = alerts[0] || { severity: 'INFO', messages: [] };

  // 1. Atualiza o Card de Classificação Geral do Dia
  updateGeneralStatus(todayAlert.severity);

  // 2. Atualiza o Card da Janela de Pulverização (com base na velocidade do vento)
  todayWindValue.textContent = `${today.wind_speed_max_kmh.toFixed(1)} km/h`;
  if (today.wind_speed_max_kmh >= 20.0) {
    // Vento acima de 20 km/h gera risco alto de deriva dos defensivos agrícolas
    sprayStatusSub.innerHTML = `<span style="color: #f59e0b;">⚠️ Atenção: Risco de deriva em pulverização</span>`;
  } else {
    sprayStatusSub.innerHTML = `<span style="color: #10b981;">✅ Janela favorável para aplicação</span>`;
  }

  // 3. Atualiza o Card de Precipitação / Trafegabilidade do Solo
  todayRainValue.textContent = `${today.precipitation_sum_mm.toFixed(1)} mm`;
  if (today.precipitation_sum_mm >= 30.0) {
    // Chuva acumulada alta dificulta o trânsito de tratores e colheitadeiras pesadas
    soilStatusSub.innerHTML = `<span style="color: #ef4444;">🚨 Risco de atolamento / encharcamento</span>`;
  } else {
    soilStatusSub.innerHTML = `<span style="color: #10b981;">✅ Trafegabilidade de máquinas normal</span>`;
  }

  // 4. Atualiza o Card de Faixa Térmica
  todayTempValue.textContent = `${today.temp_min_c.toFixed(1)}°C / ${today.temp_max_c.toFixed(1)}°C`;

  // 5. Renderiza a lista de avisos operacionais detalhados
  renderAlerts(alerts, forecasts);

  // 6. Constrói os gráficos interativos com Chart.js
  renderCharts(forecasts);

  // 7. Constrói os cards dos próximos 3 dias de previsão
  renderDailyCards(forecasts, alerts);
}

/**
 * Modifica o estilo e o texto do badge de classificação geral do dia conforme a severidade.
 * @param {string} severity - "INFO", "ATENÇÃO" ou "CRÍTICO".
 */
function updateGeneralStatus(severity) {
  generalStatusBadge.className = 'status-badge';

  if (severity === 'CRÍTICO') {
    generalStatusBadge.classList.add('critical');
    generalStatusBadge.textContent = '🚨 Crítico';
    generalStatusSub.textContent = 'Condições meteorológicas severas identificadas.';
  } else if (severity === 'ATENÇÃO') {
    generalStatusBadge.classList.add('warning');
    generalStatusBadge.textContent = '⚠️ Atenção';
    generalStatusSub.textContent = 'Condições requerem cautela operacional no campo.';
  } else {
    generalStatusBadge.classList.add('info');
    generalStatusBadge.textContent = '✅ Favorável';
    generalStatusSub.textContent = 'Condições operacionais plenamente adequadas.';
  }
}

/**
 * Cria no HTML os blocos de alerta para cada aviso emitido pelo motor de regras agronômicas.
 */
function renderAlerts(alerts, forecasts) {
  alertsContainer.innerHTML = '';
  let hasAnyAlert = false;

  alerts.forEach((alert, idx) => {
    if (alert.has_alerts && alert.messages.length > 0) {
      hasAnyAlert = true;
      const dateLabel = forecasts[idx] ? formatDate(forecasts[idx].forecast_date) : alert.forecast_date;
      const itemClass = alert.severity === 'CRÍTICO' ? 'critical' : 'warning';

      // Cria um card visual para cada mensagem de aviso
      alert.messages.forEach((msg) => {
        const div = document.createElement('div');
        div.className = `alert-item ${itemClass}`;
        div.innerHTML = `
          <div class="alert-item-header">
            <span>Previsão para ${dateLabel}</span>
            <span>Nível: ${alert.severity}</span>
          </div>
          <div class="alert-item-body">${msg}</div>
        `;
        alertsContainer.appendChild(div);
      });
    }
  });

  // Se não houver nenhum alerta para os 3 dias, exibe uma mensagem positiva
  if (!hasAnyAlert) {
    alertsContainer.innerHTML = `
      <div class="alert-item" style="border-left-color: var(--accent-emerald);">
        <div class="alert-item-body" style="color: #a7f3d0;">
          ✅ Nenhuma anomalia meteorológica detectada para a janela de 3 dias. As operações de campo podem prosseguir normalmente.
        </div>
      </div>
    `;
  }
}

/**
 * Inicializa e renderiza os gráficos de linha e barras com a biblioteca Chart.js.
 * @param {Array} forecasts - Lista de previsões diárias.
 */
function renderCharts(forecasts) {
  // Extrai as séries de dados dos objetos de previsão
  const labels = forecasts.map(f => formatDate(f.forecast_date));
  const tempMin = forecasts.map(f => f.temp_min_c);
  const tempMax = forecasts.map(f => f.temp_max_c);
  const rainSum = forecasts.map(f => f.precipitation_sum_mm);
  const rainProb = forecasts.map(f => f.rain_probability_pct);

  // -------------------------------------------------------------
  // Gráfico 1: Curvas de Temperatura Mínima e Máxima
  // -------------------------------------------------------------
  const ctxTemp = document.getElementById('tempChart').getContext('2d');

  // Destrói a instância anterior para evitar sobreposição de canvas ao trocar de fazenda
  if (tempChartInstance) tempChartInstance.destroy();

  tempChartInstance = new Chart(ctxTemp, {
    type: 'line',
    data: {
      labels: labels,
      datasets: [
        {
          label: 'Temperatura Máxima (°C)',
          data: tempMax,
          borderColor: '#f59e0b',                        // Cor laranja
          backgroundColor: 'rgba(245, 158, 11, 0.12)',   // Preenchimento transparente
          tension: 0.35,                                 // Suavização da curva
          fill: true,
          pointRadius: 6,
        },
        {
          label: 'Temperatura Mínima (°C)',
          data: tempMin,
          borderColor: '#06b6d4',                        // Cor ciano
          backgroundColor: 'rgba(6, 182, 212, 0.12)',
          tension: 0.35,
          fill: true,
          pointRadius: 6,
        }
      ]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { labels: { color: '#94a3b8', font: { family: 'Outfit', size: 12 } } }
      },
      scales: {
        x: { ticks: { color: '#94a3b8' }, grid: { color: 'rgba(255,255,255,0.05)' } },
        y: { ticks: { color: '#94a3b8' }, grid: { color: 'rgba(255,255,255,0.05)' } }
      }
    }
  });

  // -------------------------------------------------------------
  // Gráfico 2: Barras de Precipitação (mm) + Linha de Probabilidade (%)
  // -------------------------------------------------------------
  const ctxRain = document.getElementById('rainChart').getContext('2d');

  if (rainChartInstance) rainChartInstance.destroy();

  rainChartInstance = new Chart(ctxRain, {
    data: {
      labels: labels,
      datasets: [
        {
          type: 'bar',
          label: 'Volume Previsto (mm)',
          data: rainSum,
          backgroundColor: 'rgba(16, 185, 129, 0.7)',    // Verde esmeralda
          borderColor: '#10b981',
          borderWidth: 1.5,
          borderRadius: 8,
          yAxisID: 'y'                                   // Eixo Y à esquerda (milímetros)
        },
        {
          type: 'line',
          label: 'Probabilidade de Chuva (%)',
          data: rainProb,
          borderColor: '#3b82f6',                        // Azul
          borderDash: [6, 6],                            // Linha tracejada
          pointRadius: 5,
          yAxisID: 'y1'                                  // Eixo Y à direita (porcentagem 0-100%)
        }
      ]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { labels: { color: '#94a3b8', font: { family: 'Outfit', size: 12 } } }
      },
      scales: {
        x: { ticks: { color: '#94a3b8' }, grid: { color: 'rgba(255,255,255,0.05)' } },
        y: {
          type: 'linear',
          position: 'left',
          ticks: { color: '#94a3b8' },
          grid: { color: 'rgba(255,255,255,0.05)' }
        },
        y1: {
          type: 'linear',
          position: 'right',
          max: 100,
          min: 0,
          ticks: { color: '#3b82f6' },
          grid: { drawOnChartArea: false }               // Evita poluir o gráfico desenhando grade dupla
        }
      }
    }
  });
}

/**
 * Cria os cards individuais para visualização detalhada de cada dia da previsão (hoje + 2 dias).
 */
function renderDailyCards(forecasts, alerts) {
  forecastDaysGrid.innerHTML = '';

  forecasts.forEach((fc, idx) => {
    const al = alerts[idx] || { severity: 'INFO' };
    const card = document.createElement('div');
    card.className = 'forecast-day-card';
    card.innerHTML = `
      <div class="forecast-day-date">📅 ${formatDate(fc.forecast_date)}</div>
      <div class="forecast-stat-row">
        <span style="color: var(--text-secondary);">Faixa Térmica:</span>
        <strong>${fc.temp_min_c.toFixed(1)}°C a ${fc.temp_max_c.toFixed(1)}°C</strong>
      </div>
      <div class="forecast-stat-row">
        <span style="color: var(--text-secondary);">Chuva Prevista:</span>
        <strong>${fc.precipitation_sum_mm.toFixed(1)} mm (${fc.rain_probability_pct}%)</strong>
      </div>
      <div class="forecast-stat-row">
        <span style="color: var(--text-secondary);">Vento Máximo:</span>
        <strong>${fc.wind_speed_max_kmh.toFixed(1)} km/h</strong>
      </div>
      <div class="forecast-stat-row" style="margin-top: 8px;">
        <span style="color: var(--text-secondary);">Status de Operação:</span>
        <span class="status-badge ${al.severity === 'CRÍTICO' ? 'critical' : (al.severity === 'ATENÇÃO' ? 'warning' : 'info')}" style="padding: 2px 10px; font-size: 11px;">
          ${al.severity}
        </span>
      </div>
    `;
    forecastDaysGrid.appendChild(card);
  });
}


// =====================================================================
// 4. Configuração dos Eventos e Inicialização
// =====================================================================

// Botão de atualização manual na barra superior
btnRefresh.onclick = () => {
  if (activeFarmId) {
    loadFarmReport(activeFarmId);
  }
};

// Quando a página HTML terminar de carregar, inicia o carregamento das fazendas
document.addEventListener('DOMContentLoaded', () => {
  loadFarms();
});
