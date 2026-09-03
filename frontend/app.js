/**
 * AgroClima 2.0 - Lógica Interativa do Frontend SaaS Multi-Tenant
 * 
 * GUIA DE APRENDIZADO DESTE ARQUIVO JAVASCRIPT:
 * 1. O que é este arquivo?
 *    É o motor que roda dentro do navegador web do usuário. Ele gerencia o estado da aplicação,
 *    responde a cliques de botões, envia dados para a API em Python e desenha os gráficos na tela.
 * 2. Autenticação JWT no Navegador:
 *    Quando o usuário digita e-mail e senha, o JavaScript envia para '/api/auth/login'.
 *    O Python devolve um "Token de Acesso" (string criptografada).
 *    O JavaScript salva esse token no `localStorage` (memória segura do navegador).
 * 3. Requisições Autenticadas (apiFetch):
 *    Toda vez que o usuário pede suas fazendas ou o boletim do tempo, o JavaScript coloca
 *    esse token no cabeçalho HTTP: 'Authorization: Bearer <token>'.
 * 4. Chart.js (Gráficos Interativos):
 *    Manipula elementos HTML5 `<canvas>` para plotar linhas de temperatura e barras de chuva.
 */

// =====================================================================
// Chaves de Armazenamento Local (localStorage)
// =====================================================================
const TOKEN_KEY = 'agroclima_token'; // Chave onde fica guardado o token JWT
const USER_KEY = 'agroclima_user';   // Chave onde ficam guardados o nome e plano do usuário

// =====================================================================
// Variáveis Globais de Estado da Aplicação
// =====================================================================
let activeFarmId = null;  // Guarda o ID da fazenda que está selecionada no momento
let farmsCache = [];      // Guarda a lista de fazendas recebida do backend
let currentUser = null;   // Guarda os dados do usuário atualmente logado

// Instâncias dos gráficos do Chart.js (necessárias para destruir o gráfico antigo ao trocar de fazenda)
let tempChartInstance = null;
let rainChartInstance = null;

// =====================================================================
// Seleção dos Elementos HTML do DOM (Document Object Model)
// Criamos referências diretas aos IDs do HTML para manipular valores e textos
// =====================================================================
const loadingOverlay = document.getElementById('loadingOverlay');
const loadingText = document.getElementById('loadingText');

// Modais e Telas de Autenticação
const authOverlay = document.getElementById('authOverlay');
const farmModalOverlay = document.getElementById('farmModalOverlay');
const authAlert = document.getElementById('authAlert');

// Abas e Formulários de Login/Cadastro
const tabLogin = document.getElementById('tabLogin');
const tabRegister = document.getElementById('tabRegister');
const loginForm = document.getElementById('loginForm');
const registerForm = document.getElementById('registerForm');
const authSubtitle = document.getElementById('authSubtitle');

// Barra Lateral (Sidebar) e Dados do Perfil
const userPlanBadge = document.getElementById('userPlanBadge');
const userNameDisplay = document.getElementById('userNameDisplay');
const userFarmsQuota = document.getElementById('userFarmsQuota');
const farmListEl = document.getElementById('farmList');

// Topbar (Cabeçalho da Página)
const displayFarmName = document.getElementById('displayFarmName');
const displayCoordsAndDate = document.getElementById('displayCoordsAndDate');
const btnRefresh = document.getElementById('btnRefresh');
const btnDeleteFarm = document.getElementById('btnDeleteFarm');

// Cards de Indicadores Rápidos do Dia de Hoje
const generalStatusBadge = document.getElementById('generalStatusBadge');
const generalStatusSub = document.getElementById('generalStatusSub');
const todayWindValue = document.getElementById('todayWindValue');
const sprayStatusSub = document.getElementById('sprayStatusSub');
const todayRainValue = document.getElementById('todayRainValue');
const soilStatusSub = document.getElementById('soilStatusSub');
const todayTempValue = document.getElementById('todayTempValue');

// Containers de Alertas Operacionais e Cards Diários
const alertsContainer = document.getElementById('alertsContainer');
const forecastDaysGrid = document.getElementById('forecastDaysGrid');


// =====================================================================
// Funções Utilitárias de Interface e Rede
// =====================================================================

/**
 * Controla a exibição do spinner de carregamento na tela.
 * @param {boolean} show - Se true exibe o spinner; se false oculta.
 * @param {string} message - Texto informativo exibido abaixo do spinner.
 */
function showLoading(show, message = 'Carregando dados agroclimáticos...') {
  if (loadingText) loadingText.textContent = message;
  loadingOverlay.style.display = show ? 'flex' : 'none';
}

/**
 * Converte data ISO ('YYYY-MM-DD') para o padrão brasileiro ('DD/MM').
 */
function formatDate(isoStr) {
  const parts = isoStr.split('-');
  return parts.length === 3 ? `${parts[2]}/${parts[1]}` : isoStr;
}

/**
 * Wrapper inteligente para requisições HTTP (Fetch API).
 * Injeta automaticamente o token JWT no cabeçalho 'Authorization: Bearer <token>'
 * para que o backend em Python saiba quem é o cliente que está chamando.
 * Se o token estiver vencido ou inválido (status 401), desloga o usuário e abre a tela de login.
 */
async function apiFetch(endpoint, options = {}) {
  const token = localStorage.getItem(TOKEN_KEY);
  const headers = {
    'Content-Type': 'application/json',
    ...(options.headers || {}),
  };

  // Se houver um token salvo no navegador, anexa na requisição
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }

  const res = await fetch(endpoint, { ...options, headers });

  // Se o backend responder 401 Unauthorized, a sessão expirou
  if (res.status === 401) {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
    currentUser = null;
    authOverlay.style.display = 'flex';
    return res;
  }

  return res;
}


// =====================================================================
// 1. Gestão de Autenticação (Login, Cadastro e Logout)
// =====================================================================

/**
 * Verifica se o usuário já possui login salvo no navegador ao abrir a página.
 * Se sim, carrega suas fazendas; se não, exibe o modal de Login.
 */
function checkSession() {
  const token = localStorage.getItem(TOKEN_KEY);
  const userJson = localStorage.getItem(USER_KEY);

  if (!token || !userJson) {
    authOverlay.style.display = 'flex';
    return false;
  }

  try {
    currentUser = JSON.parse(userJson);
    authOverlay.style.display = 'none';
    updateUserInterface();
    loadFarms();
    return true;
  } catch {
    handleLogout();
    return false;
  }
}

/**
 * Alterna visualmente entre a aba de 'Entrar' e a aba de 'Criar Conta'.
 */
function switchAuthTab(tab) {
  authAlert.style.display = 'none';
  if (tab === 'login') {
    tabLogin.classList.add('active');
    tabRegister.classList.remove('active');
    loginForm.style.display = 'block';
    registerForm.style.display = 'none';
    authSubtitle.textContent = 'Acesse sua conta para monitorar suas propriedades';
  } else {
    tabRegister.classList.add('active');
    tabLogin.classList.remove('active');
    registerForm.style.display = 'block';
    loginForm.style.display = 'none';
    authSubtitle.textContent = 'Crie sua conta para receber alertas e previsões de campo';
  }
}

/**
 * Envia o formulário de Login para o endpoint POST /api/auth/login do Python.
 */
async function handleLogin(e) {
  e.preventDefault(); // Impede o recarregamento padrão da página HTML
  authAlert.style.display = 'none';
  showLoading(true, 'Autenticando...');

  const email = document.getElementById('loginEmail').value;
  const password = document.getElementById('loginPassword').value;

  try {
    const res = await fetch('/api/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password }),
    });

    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Falha na autenticação.');

    // Salva o token JWT e dados do plano no navegador
    localStorage.setItem(TOKEN_KEY, data.access_token);
    localStorage.setItem(USER_KEY, JSON.stringify({
      name: data.user_name,
      planName: data.plan_name,
      planId: data.plan_id,
      maxFarms: data.max_farms,
    }));

    currentUser = {
      name: data.user_name,
      planName: data.plan_name,
      planId: data.plan_id,
      maxFarms: data.max_farms,
    };

    authOverlay.style.display = 'none';
    updateUserInterface();
    loadFarms();
  } catch (err) {
    authAlert.textContent = err.message;
    authAlert.style.display = 'block';
  } finally {
    showLoading(false);
  }
}

/**
 * Envia o formulário de Cadastro para o endpoint POST /api/auth/register do Python.
 */
async function handleRegister(e) {
  e.preventDefault();
  authAlert.style.display = 'none';
  showLoading(true, 'Criando sua conta SaaS...');

  const full_name = document.getElementById('regName').value;
  const email = document.getElementById('regEmail').value;
  const farm = document.getElementById('regFarm').value;
  const password = document.getElementById('regPassword').value;
  const plan_id = document.getElementById('regPlan').value;

  try {
    const res = await fetch('/api/auth/register', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        full_name, // iago
        email, // [EMAIL_ADDRESS]
        password, // hash = sdfsdf
        plan_id, // 1=free, 2=pro, 3=enterprise
        farm_name: farm, // Envia o nome da fazenda digitado pelo usuário // testando
      }),
    });

    const data = await res.json(); // {"token":"eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJjMzhkYjM1OC1kYTc1LTRkNTYtOGU3Yi0wYmZlYTAxYmJkZDgiLCJhdXRoX3R5cGUiOiJhY2Nlc3MifQ.8k1_G6Yy8qVj2h6u2e2e6e6e6e6e6e6e6e6e6e6e6e6e6e6e6e6e6e6e6e6e6e6e6e6e6e6e6e6e6e6e","token_type":"bearer","user_name":"iago","plan_name":"free","plan_id":"free","max_farms":1}
    if (!res.ok) throw new Error(data.detail || 'Erro ao registrar usuário.'); // Erro ao registrar usuário.

    localStorage.setItem(TOKEN_KEY, data.access_token); // eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJjMzhkYjM1OC1kYTc1LTRkNTYtOGU3Yi0wYmZlYTAxYmJkZDgiLCJhdXRoX3R5cGUiOiJhY2Nlc3MifQ.8k1_G6Yy8qVj2h6u2e2e6e6e6e6e6e6e6e6e6e6e6e6e6e6e6e6e6e6e6e6e6e6e6e6e6e6e6e6e6e6e
    localStorage.setItem(USER_KEY, JSON.stringify({
      name: data.user_name,
      planName: data.plan_name,
      planId: data.plan_id,
      maxFarms: data.max_farms,
    })); // {"name":"iago","planName":"free","planId":"free","maxFarms":1}

    currentUser = {
      name: data.user_name,
      planName: data.plan_name,
      planId: data.plan_id,
      maxFarms: data.max_farms,
    }; // { name: 'iago', planName: 'free', planId: 'free', maxFarms: 1 }

    authOverlay.style.display = 'none';
    updateUserInterface();
    loadFarms();
  } catch (err) {
    authAlert.textContent = err.message;
    authAlert.style.display = 'block';
  } finally {
    showLoading(false);
  }
}

/**
 * Encerra a sessão: remove os tokens locais e reabre o modal de login.
 */
function handleLogout() {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(USER_KEY);
  currentUser = null;
  activeFarmId = null;
  farmsCache = [];
  authOverlay.style.display = 'flex';
}

/**
 * Atualiza o nome do produtor e o badge do plano na barra lateral.
 */
function updateUserInterface() {
  if (!currentUser) return;
  userNameDisplay.textContent = currentUser.name;
  userPlanBadge.textContent = currentUser.planName;
}


// =====================================================================
// 2. Gestão de Fazendas (Isolamento Multi-Tenant por Cliente)
// =====================================================================

/**
 * Busca apenas as fazendas pertencentes ao usuário logado via GET /api/farms.
 */
async function loadFarms() {
  try {
    const res = await apiFetch('/api/farms');
    if (!res.ok) return;

    farmsCache = await res.json();

    // Atualiza o contador de cotas (ex: '2 / 5 propriedades')
    const max = currentUser ? currentUser.maxFarms : 1;
    userFarmsQuota.textContent = `${farmsCache.length} / ${max} propriedades`;

    renderFarmList();

    if (farmsCache.length > 0) {
      const stillExists = farmsCache.some(f => f.id === activeFarmId);
      selectFarm(stillExists ? activeFarmId : farmsCache[0].id);
      if (btnDeleteFarm) btnDeleteFarm.style.display = 'inline-block';
    } else {
      activeFarmId = null;
      displayFarmName.textContent = "Nenhuma fazenda cadastrada";
      displayCoordsAndDate.textContent = "Clique no botão '+' para adicionar sua primeira propriedade rural.";
      if (btnDeleteFarm) btnDeleteFarm.style.display = 'none';
      clearDashboard();
    }
  } catch (err) {
    console.error('Erro ao listar fazendas:', err);
  }
}

/**
 * Cria dinamicamente no HTML os botões de cada propriedade rural do cliente na barra lateral.
 */
function renderFarmList() {
  farmListEl.innerHTML = '';

  farmsCache.forEach((farm) => {
    const btn = document.createElement('button');
    btn.className = `farm-btn ${farm.id === activeFarmId ? 'active' : ''}`;
    btn.innerHTML = `
      <span class="title">${farm.name}</span>
      <span class="sub">${farm.crop} • Lat: ${farm.latitude.toFixed(2)}, Lon: ${farm.longitude.toFixed(2)}</span>
    `;
    btn.onclick = () => selectFarm(farm.id);
    farmListEl.appendChild(btn);
  });
}

/**
 * Define qual propriedade está selecionada e dispara a busca da sua previsão do tempo.
 */
function selectFarm(farmId) {
  activeFarmId = farmId;
  renderFarmList();
  loadFarmReport(farmId);
}

// Funções do Modal de Cadastro de Fazenda
function openFarmModal() {
  // Checa se o usuário atingiu o limite de fazendas do seu plano antes de abrir o modal
  const max = currentUser ? currentUser.maxFarms : 1;
  if (farmsCache.length >= max) {
    alert(`Limite de propriedades atingido para o seu plano (${max} fazenda(s)). Faça upgrade para o Plano Pro para cadastrar mais.`);
    return;
  }
  farmModalOverlay.style.display = 'flex';
}

function closeFarmModal() {
  farmModalOverlay.style.display = 'none';
}

/**
 * Cadastra uma nova propriedade enviando os dados para POST /api/farms.
 */
async function handleCreateFarm(e) {
  e.preventDefault();
  showLoading(true, 'Cadastrando nova propriedade...');

  const name = document.getElementById('newFarmName').value;
  const latitude = parseFloat(document.getElementById('newFarmLat').value);
  const longitude = parseFloat(document.getElementById('newFarmLon').value);
  const crop = document.getElementById('newFarmCrop').value;

  try {
    const res = await apiFetch('/api/farms', {
      method: 'POST',
      body: JSON.stringify({ name, latitude, longitude, crop }),
    });

    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Erro ao cadastrar fazenda.');

    closeFarmModal();
    // Limpa os campos do formulário
    document.getElementById('newFarmName').value = '';
    document.getElementById('newFarmLat').value = '';
    document.getElementById('newFarmLon').value = '';

    await loadFarms();
    selectFarm(data.id);
  } catch (err) {
    alert(`Aviso: ${err.message}`);
  } finally {
    showLoading(false);
  }
}

/**
 * Remove a fazenda atualmente aberta via DELETE /api/farms/{id}.
 */
async function handleDeleteCurrentFarm() {
  if (!activeFarmId) return;
  const current = farmsCache.find(f => f.id === activeFarmId);
  const name = current ? current.name : 'esta propriedade';

  if (!confirm(`Tem certeza que deseja excluir a fazenda "${name}"?`)) {
    return;
  }

  showLoading(true, 'Removendo propriedade...');
  try {
    const res = await apiFetch(`/api/farms/${encodeURIComponent(activeFarmId)}`, {
      method: 'DELETE',
    });

    if (!res.ok) {
      const data = await res.json();
      throw new Error(data.detail || 'Erro ao remover fazenda.');
    }

    await loadFarms();
  } catch (err) {
    alert(`Aviso: ${err.message}`);
  } finally {
    showLoading(false);
  }
}


// =====================================================================
// 3. Relatório Meteorológico & Gráficos Interativos
// =====================================================================

/**
 * Consulta a previsão do tempo e alertas da fazenda ativa via GET /api/report?farm_id=...
 */
async function loadFarmReport(farmId) {
  showLoading(true, 'Processando modelos meteorológicos...');

  try {
    const res = await apiFetch(`/api/report?farm_id=${encodeURIComponent(farmId)}`);
    if (!res.ok) {
      const errorData = await res.json();
      throw new Error(errorData.detail || 'Erro ao processar dados meteorológicos');
    }

    const report = await res.json();
    renderDashboard(report);
  } catch (err) {
    console.error('Erro ao obter relatório:', err);
  } finally {
    showLoading(false);
  }
}

/**
 * Limpa os dados da tela caso o produtor não possua nenhuma fazenda cadastrada.
 */
function clearDashboard() {
  generalStatusBadge.textContent = "--";
  generalStatusSub.textContent = "Selecione uma fazenda";
  todayWindValue.textContent = "-- km/h";
  todayRainValue.textContent = "-- mm";
  todayTempValue.textContent = "--°C / --°C";
  alertsContainer.innerHTML = '<div style="color: var(--text-muted); font-size: 13px;">Nenhuma propriedade ativa.</div>';
  forecastDaysGrid.innerHTML = '';
  if (tempChartInstance) tempChartInstance.destroy();
  if (rainChartInstance) rainChartInstance.destroy();
}

/**
 * Distribui as informações do boletim meteorológico nos cards visuais e gráficos.
 */
function renderDashboard(report) {
  displayFarmName.textContent = report.farm_name;
  displayCoordsAndDate.textContent = `Lat: ${report.latitude.toFixed(4)} | Lon: ${report.longitude.toFixed(4)} • Atualizado em ${report.generated_at_str}`;

  const forecasts = report.forecasts || [];
  const alerts = report.alerts || [];

  if (forecasts.length === 0) return;

  const today = forecasts[0];
  const todayAlert = alerts[0] || { severity: 'INFO', messages: [] };

  // 1. Atualiza Status Geral de Risco
  updateGeneralStatus(todayAlert.severity);

  // 2. Janela de Pulverização (Avaliação de velocidade do vento e risco de deriva)
  todayWindValue.textContent = `${today.wind_speed_max_kmh.toFixed(1)} km/h`;
  if (today.wind_speed_max_kmh >= 20.0) {
    sprayStatusSub.innerHTML = `<span style="color: #f59e0b;">⚠️ Atenção: Risco de deriva em pulverização</span>`;
  } else {
    sprayStatusSub.innerHTML = `<span style="color: #10b981;">✅ Janela favorável para aplicação</span>`;
  }

  // 3. Chuva e Trafegabilidade do Solo
  todayRainValue.textContent = `${today.precipitation_sum_mm.toFixed(1)} mm`;
  if (today.precipitation_sum_mm >= 30.0) {
    soilStatusSub.innerHTML = `<span style="color: #ef4444;">🚨 Risco de atolamento / encharcamento</span>`;
  } else {
    soilStatusSub.innerHTML = `<span style="color: #10b981;">✅ Trafegabilidade de máquinas normal</span>`;
  }

  // 4. Faixa Térmica
  todayTempValue.textContent = `${today.temp_min_c.toFixed(1)}°C / ${today.temp_max_c.toFixed(1)}°C`;

  // 5. Lista de Alertas Operacionais
  renderAlerts(alerts, forecasts);

  // 6. Gráficos do Chart.js
  renderCharts(forecasts);

  // 7. Cards dos 3 dias
  renderDailyCards(forecasts, alerts);
}

/**
 * Atualiza cores e textos do badge de classificação (Favorável / Atenção / Crítico).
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
 * Desenha na tela os blocos de avisos operacionais do gerente de campo.
 */
function renderAlerts(alerts, forecasts) {
  alertsContainer.innerHTML = '';
  let hasAnyAlert = false;

  alerts.forEach((alert, idx) => {
    if (alert.has_alerts && alert.messages.length > 0) {
      hasAnyAlert = true;
      const dateLabel = forecasts[idx] ? formatDate(forecasts[idx].forecast_date) : alert.forecast_date;
      const itemClass = alert.severity === 'CRÍTICO' ? 'critical' : 'warning';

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

  if (!hasAnyAlert) {
    alertsContainer.innerHTML = `
      <div class="alert-item" style="border-left-color: var(--accent-emerald);">
        <div class="alert-item-body" style="color: #a7f3d0;">
          ✅ Nenhuma anomalia meteorológica detectada para os próximos 3 dias. Operações de campo liberadas.
        </div>
      </div>
    `;
  }
}

/**
 * Inicializa e desenha os gráficos de Temperatura e Chuva utilizando a biblioteca Chart.js.
 */
function renderCharts(forecasts) {
  const labels = forecasts.map(f => formatDate(f.forecast_date));
  const tempMin = forecasts.map(f => f.temp_min_c);
  const tempMax = forecasts.map(f => f.temp_max_c);
  const rainSum = forecasts.map(f => f.precipitation_sum_mm);
  const rainProb = forecasts.map(f => f.rain_probability_pct);

  // Gráfico 1: Curvas de Temperatura Mínima e Máxima
  const ctxTemp = document.getElementById('tempChart').getContext('2d');
  if (tempChartInstance) tempChartInstance.destroy();

  tempChartInstance = new Chart(ctxTemp, {
    type: 'line',
    data: {
      labels: labels,
      datasets: [
        {
          label: 'Máxima (°C)',
          data: tempMax,
          borderColor: '#f59e0b',
          backgroundColor: 'rgba(245, 158, 11, 0.12)',
          tension: 0.35,
          fill: true,
          pointRadius: 6,
        },
        {
          label: 'Mínima (°C)',
          data: tempMin,
          borderColor: '#06b6d4',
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

  // Gráfico 2: Volume de Chuva (Barras) + Probabilidade (Linha)
  const ctxRain = document.getElementById('rainChart').getContext('2d');
  if (rainChartInstance) rainChartInstance.destroy();

  rainChartInstance = new Chart(ctxRain, {
    data: {
      labels: labels,
      datasets: [
        {
          type: 'bar',
          label: 'Volume (mm)',
          data: rainSum,
          backgroundColor: 'rgba(16, 185, 129, 0.7)',
          borderColor: '#10b981',
          borderWidth: 1.5,
          borderRadius: 8,
          yAxisID: 'y'
        },
        {
          type: 'line',
          label: 'Probabilidade (%)',
          data: rainProb,
          borderColor: '#3b82f6',
          borderDash: [6, 6],
          pointRadius: 5,
          yAxisID: 'y1'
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
          grid: { drawOnChartArea: false }
        }
      }
    }
  });
}

/**
 * Cria os cards detalhados dos próximos 3 dias.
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
        <span style="color: var(--text-secondary);">Status:</span>
        <span class="status-badge ${al.severity === 'CRÍTICO' ? 'critical' : (al.severity === 'ATENÇÃO' ? 'warning' : 'info')}" style="padding: 2px 10px; font-size: 11px;">
          ${al.severity}
        </span>
      </div>
    `;
    forecastDaysGrid.appendChild(card);
  });
}

// Botão de Atualização Manual
btnRefresh.onclick = () => {
  if (activeFarmId) {
    loadFarmReport(activeFarmId);
  }
};

// Inicialização da Aplicação ao carregar o HTML
document.addEventListener('DOMContentLoaded', () => {
  checkSession();
});
