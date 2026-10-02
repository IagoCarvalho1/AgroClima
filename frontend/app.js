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

// Novos Elementos da Seção Operacional Hero e Gauge de Vento
const clockDisplay = document.getElementById('clockDisplay');
const weatherHeroIcon = document.getElementById('weatherHeroIcon');
const weatherHeroTemp = document.getElementById('weatherHeroTemp');
const weatherHeroDesc = document.getElementById('weatherHeroDesc');
const sprayDriftCapsule = document.getElementById('sprayDriftCapsule');
const sprayDriftText = document.getElementById('sprayDriftText');
const gaugeDigitalVal = document.getElementById('gaugeDigitalVal');
const gaugeNeedleGroup = document.getElementById('gaugeNeedleGroup');
const gaugeArcFill = document.getElementById('gaugeArcFill');
const gaugeFooterHint = document.getElementById('gaugeFooterHint');
const navFarmCounter = document.getElementById('navFarmCounter');
const mainSidebar = document.getElementById('mainSidebar');
const sidebarBackdrop = document.getElementById('sidebarBackdrop');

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
 * Higieniza textos antes de inserir no DOM para mitigar vulnerabilidades de Cross-Site Scripting (XSS).
 * 
 * 🛡️ FUNCIONAMENTO TÉCNICO (PREVENÇÃO DE INJEÇÃO XSS):
 * - O que é XSS (Cross-Site Scripting)?
 *   Ocorre quando dados fornecidos por usuários (ex.: nome da fazenda) contêm tags HTML
 *   ou código JavaScript (como `<script>alert('ataque')</script>`).
 * - Se inseridos diretamente em elementos com `innerHTML`, o navegador interpreta e executa esse script.
 * - Esta função substitui caracteres especiais por entidades HTML seguras:
 *   - `<` torna-se `&lt;` (impede a criação de tags HTML interpretáveis).
 *   - `>` torna-se `&gt;`.
 *   - `&` torna-se `&amp;`.
 *   - `"` torna-se `&quot;` e `'` torna-se `&#039;`.
 * - Dessa forma, o navegador renderiza o texto de forma puramente literal, sem execução de código.
 */
function escapeHtml(str) {
  if (str === null || str === undefined) return '';
  return String(str)
    .replace(/&/g, '&amp;')   // Transforma & em &amp;
    .replace(/</g, '&lt;')    // Transforma < em &lt; (impede abrir tags HTML)
    .replace(/>/g, '&gt;')    // Transforma > em &gt; (impede fechar tags HTML)
    .replace(/"/g, '&quot;')  // Transforma aspas duplas em código seguro
    .replace(/'/g, '&#039;'); // Transforma aspas simples em código seguro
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
  if (userPlanBadge) {
    userPlanBadge.innerHTML = `
      <span class="pro-badge-gem">🌱</span>
      <span class="pro-badge-text">${(currentUser.planName || 'PRO PLAN').toUpperCase()}</span>
    `;
  }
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
 * Cria dinamicamente no HTML os botões/cards de cada propriedade rural do cliente na barra lateral.
 * Renderiza cards ricos com miniatura aérea de satélite, tag da cultura e dados resumidos.
 */
function renderFarmList() {
  farmListEl.innerHTML = '';

  if (navFarmCounter) {
    navFarmCounter.textContent = farmsCache.length;
  }

  farmsCache.forEach((farm, index) => {
    const card = document.createElement('div');
    const isActive = farm.id === activeFarmId;
    card.className = `farm-card ${isActive ? 'active' : ''}`;

    // Escolhe a miniatura de acordo com a cultura ou índice para variação realista
    const cropLower = (farm.crop || '').toLowerCase();
    let thumbSrc = '/static/imagens/satellite_thumb.jpg';
    if (cropLower.includes('soja') || cropLower.includes('soy')) {
      thumbSrc = '/static/imagens/crop_soybean_thumb.jpg';
    } else if (cropLower.includes('milho') || cropLower.includes('corn')) {
      thumbSrc = '/static/imagens/crop_corn_thumb.jpg';
    } else if (index % 2 === 1) {
      thumbSrc = '/static/imagens/crop_corn_thumb.jpg';
    }

    card.innerHTML = `
      <div class="farm-thumb-box">
        <img src="${thumbSrc}" alt="${farm.name}" class="farm-thumb-img" onerror="this.src='/static/imagens/satellite_thumb.jpg';">
      </div>
      <div class="farm-info-col">
        <div class="farm-title-row">
          <span class="farm-card-name" title="${farm.name}">${farm.name}</span>
          <span class="farm-crop-tag">${farm.crop || 'Talhão'}</span>
        </div>
        <div class="farm-metrics-row">
          <span class="farm-metric-item">🛰️ ${farm.latitude.toFixed(2)}, ${farm.longitude.toFixed(2)}</span>
          <span class="farm-status-pill" title="Sensor online"></span>
        </div>
      </div>
    `;

    card.onclick = () => {
      selectFarm(farm.id);
      // Em mobile, fecha a sidebar ao selecionar uma fazenda
      if (window.innerWidth <= 900) {
        toggleSidebar(false);
      }
    };

    farmListEl.appendChild(card);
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
  if (weatherHeroTemp) weatherHeroTemp.textContent = "--°C";
  if (weatherHeroDesc) weatherHeroDesc.textContent = "Aguardando seleção";
  if (gaugeDigitalVal) gaugeDigitalVal.textContent = "--";
  updateWindGauge(0);
  alertsContainer.innerHTML = '<div style="color: var(--text-muted); font-size: 13px;">Nenhuma propriedade ativa.</div>';
  forecastDaysGrid.innerHTML = '';
  if (tempChartInstance) tempChartInstance.destroy();
  if (rainChartInstance) rainChartInstance.destroy();
}

/**
 * Atualiza o velocímetro analógico/digital de velocidade do vento (Gauge SVG)
 * @param {number} windSpeedKmh - Velocidade do vento em km/h
 */
function updateWindGauge(windSpeedKmh) {
  if (!gaugeNeedleGroup || !gaugeArcFill || !gaugeDigitalVal) return;

  const speed = Math.max(0, windSpeedKmh || 0);
  gaugeDigitalVal.textContent = speed.toFixed(1);

  // Mapeamento angular:
  // Escala: 0 km/h = -135° | 20 km/h = 0° | 40+ km/h = +135° (amplitude total de 270 graus)
  const maxScaleSpeed = 40.0;
  const ratio = Math.min(1.0, speed / maxScaleSpeed);
  const angleDeg = -135 + (ratio * 270);
  gaugeNeedleGroup.style.transform = `rotate(${angleDeg}deg)`;

  // Comprimento do arco no SVG: 353.43
  const totalArcLength = 353.43;
  const strokeOffset = totalArcLength - (ratio * totalArcLength);
  gaugeArcFill.style.strokeDashoffset = strokeOffset;

  // Cápsula de Risco de Deriva e Dica de Operação
  if (sprayDriftCapsule && sprayDriftText) {
    if (speed < 12.0) {
      sprayDriftCapsule.className = 'spray-drift-capsule safe';
      sprayDriftText.textContent = 'DERIVA BAIXA • SEGURO';
      if (gaugeFooterHint) gaugeFooterHint.innerHTML = '✅ Condição ideal para pulverização (&lt; 15 km/h)';
    } else if (speed <= 19.5) {
      sprayDriftCapsule.className = 'spray-drift-capsule';
      sprayDriftText.textContent = 'SPRAY DRIFT RISK';
      if (gaugeFooterHint) gaugeFooterHint.innerHTML = '⚠️ Atenção: Monitorar bicos de gotas médias/grossas';
    } else {
      sprayDriftCapsule.className = 'spray-drift-capsule critical';
      sprayDriftText.textContent = 'ALTO RISCO DE DERIVA';
      if (gaugeFooterHint) gaugeFooterHint.innerHTML = '🚨 Desaconselhada aplicação: Vento acima de 20 km/h';
    }
  }
}

/**
 * Atualiza o relógio de campo ao vivo e condição meteorológica hero
 */
function updateHeroWeatherCondition(today) {
  if (clockDisplay) {
    const now = new Date();
    const hours = String(now.getHours()).padStart(2, '0');
    const mins = String(now.getMinutes()).padStart(2, '0');
    clockDisplay.textContent = `${hours}:${mins} • Horário de Campo`;
  }

  if (weatherHeroTemp && today) {
    // Estimativa da temperatura do momento atual (média ponderada da faixa do dia)
    const currentEst = ((today.temp_min_c * 0.3) + (today.temp_max_c * 0.7)).toFixed(1);
    weatherHeroTemp.textContent = `${currentEst}°C`;
  }

  if (weatherHeroIcon && weatherHeroDesc && today) {
    if (today.precipitation_sum_mm >= 5.0) {
      weatherHeroIcon.textContent = '🌧️';
      weatherHeroDesc.textContent = 'Precipitação em Campo';
    } else if (today.rain_probability_pct >= 45) {
      weatherHeroIcon.textContent = '⛅';
      weatherHeroDesc.textContent = 'Instabilidade / Parcialmente Nublado';
    } else {
      weatherHeroIcon.textContent = '☀️';
      weatherHeroDesc.textContent = 'Céu Aberto / Alta Radiação';
    }
  }
}

/**
 * Distribui as informações do boletim meteorológico nos cards visuais e gráficos.
 */
function renderDashboard(report) {
  currentReportCache = report;
  displayFarmName.textContent = report.farm_name;
  displayCoordsAndDate.textContent = `Lat: ${report.latitude.toFixed(4)} | Lon: ${report.longitude.toFixed(4)} • Atualizado em ${report.generated_at_str}`;

  const forecasts = report.forecasts || [];
  const alerts = report.alerts || [];

  if (forecasts.length === 0) return;

  const today = forecasts[0];
  const todayAlert = alerts[0] || { severity: 'INFO', messages: [] };

  // 1. Atualiza Hero Weather & Horário de Campo
  updateHeroWeatherCondition(today);

  // 2. Atualiza Velocímetro (Gauge Analógico / Digital) e Janela de Pulverização
  updateWindGauge(today.wind_speed_max_kmh);

  // 3. Atualiza Status Geral de Risco
  updateGeneralStatus(todayAlert.severity);

  // 4. Card Métrico de Vento
  todayWindValue.textContent = `${today.wind_speed_max_kmh.toFixed(1)} km/h`;
  if (today.wind_speed_max_kmh >= 20.0) {
    sprayStatusSub.innerHTML = `<span style="color: #ef4444;">🚨 Vento Forte: Risco de deriva em pulverização</span>`;
  } else if (today.wind_speed_max_kmh >= 12.0) {
    sprayStatusSub.innerHTML = `<span style="color: #f59e0b;">⚠️ Atenção: Monitorar deriva de defensivos</span>`;
  } else {
    sprayStatusSub.innerHTML = `<span style="color: #10b981;">✅ Janela favorável para aplicação</span>`;
  }

  // 5. Chuva e Trafegabilidade do Solo
  todayRainValue.textContent = `${today.precipitation_sum_mm.toFixed(1)} mm`;
  if (today.precipitation_sum_mm >= 30.0) {
    soilStatusSub.innerHTML = `<span style="color: #ef4444;">🚨 Risco de atolamento / encharcamento</span>`;
  } else if (today.precipitation_sum_mm >= 10.0) {
    soilStatusSub.innerHTML = `<span style="color: #f59e0b;">⚠️ Solo úmido: Atenção a cargas pesadas</span>`;
  } else {
    soilStatusSub.innerHTML = `<span style="color: #10b981;">✅ Trafegabilidade de máquinas normal</span>`;
  }

  // 6. Faixa Térmica
  todayTempValue.textContent = `${today.temp_min_c.toFixed(1)}°C / ${today.temp_max_c.toFixed(1)}°C`;

  // 7. Lista de Alertas Operacionais
  renderAlerts(alerts, forecasts);

  // 8. Gráficos do Chart.js
  renderCharts(forecasts);

  // 9. Cards dos 3 dias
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

// Cache do relatório atual para filtros interativos
let currentReportCache = null;
let currentWeatherMode = 'radiation'; // 'radiation' | 'coverage' | 'rain' | 'humidity'

// =====================================================================
// 4. Interatividade da Barra de Condições Climáticas
// (Radiação, Cobertura, Chuva, Umidade)
// =====================================================================

/**
 * Alterna a visualização da métrica hero em destaque
 * @param {'radiation' | 'coverage' | 'rain' | 'humidity'} mode
 */
function switchWeatherMode(mode) {
  currentWeatherMode = mode;

  // Atualiza botões ativos na strip
  const stripIds = {
    radiation: 'stripItemRadiation',
    coverage: 'stripItemCoverage',
    rain: 'stripItemRain',
    humidity: 'stripItemHumidity',
  };

  Object.entries(stripIds).forEach(([key, id]) => {
    const el = document.getElementById(id);
    if (el) {
      if (key === mode) {
        el.classList.add('active');
      } else {
        el.classList.remove('active');
      }
    }
  });

  const today = (currentReportCache && currentReportCache.forecasts && currentReportCache.forecasts[0]) || null;

  if (mode === 'radiation') {
    if (weatherHeroIcon) weatherHeroIcon.textContent = '☀️';
    if (weatherHeroDesc) weatherHeroDesc.textContent = 'Radiação Solar & UV Direto';
    if (today && weatherHeroTemp) {
      const currentEst = ((today.temp_min_c * 0.3) + (today.temp_max_c * 0.7)).toFixed(1);
      weatherHeroTemp.textContent = `${currentEst}°C`;
    }
    showToast('☀️ Exibindo Índice de Radiação Solar e Faixa Térmica');
  } else if (mode === 'coverage') {
    if (weatherHeroIcon) weatherHeroIcon.textContent = '⛅';
    if (weatherHeroDesc) weatherHeroDesc.textContent = 'Cobertura de Nuvens & Fotossíntese';
    if (today && weatherHeroTemp) {
      const cloudEst = today.rain_probability_pct > 50 ? '78%' : (today.rain_probability_pct > 20 ? '42%' : '15%');
      weatherHeroTemp.textContent = cloudEst;
    }
    showToast('⛅ Cobertura de Nuvens calculada para o talhão ativo');
  } else if (mode === 'rain') {
    if (weatherHeroIcon) weatherHeroIcon.textContent = '🌧️';
    if (weatherHeroDesc) weatherHeroDesc.textContent = 'Precipitação Acumulada no Talhão';
    if (today && weatherHeroTemp) {
      weatherHeroTemp.textContent = `${today.precipitation_sum_mm.toFixed(1)} mm`;
    }
    showToast(`🌧️ Volume de Chuva Previsto: ${today ? today.precipitation_sum_mm.toFixed(1) : '0.0'} mm (${today ? today.rain_probability_pct : 0}%)`);
  } else if (mode === 'humidity') {
    if (weatherHeroIcon) weatherHeroIcon.textContent = '💧';
    if (weatherHeroDesc) weatherHeroDesc.textContent = 'Umidade Relativa do Solo & Ar';
    if (today && weatherHeroTemp) {
      const humEst = today.precipitation_sum_mm > 5 ? '88%' : (today.temp_max_c > 32 ? '48%' : '62%');
      weatherHeroTemp.textContent = humEst;
    }
    showToast('💧 Telemetria de Umidade Relativa do Ar e Solo');
  }
}

// =====================================================================
// 5. Navegação do Menu Lateral (Dashboard, Properties, Data Science, Reports, Settings)
// =====================================================================

/**
 * Controla os cliques no menu lateral holográfico
 * @param {'dashboard' | 'properties' | 'datascience' | 'reports' | 'settings'} sectionId
 * @param {Event} [event]
 */
function navigateSection(sectionId, event) {
  if (event) event.preventDefault();

  // Atualiza classe active nos links
  const navMap = {
    dashboard: 'navDashboard',
    properties: 'navProperties',
    datascience: 'navDataScience',
    'alerts-history': 'navAlertsHistory',
    reports: 'navReports',
    settings: 'navSettings',
  };

  Object.entries(navMap).forEach(([key, id]) => {
    const el = document.getElementById(id);
    if (el) {
      if (key === sectionId) el.classList.add('active');
      else el.classList.remove('active');
    }
  });

  if (window.innerWidth <= 900) {
    toggleSidebar(false);
  }

  if (sectionId === 'dashboard') {
    const mainArea = document.querySelector('.main-content');
    if (mainArea) mainArea.scrollTo({ top: 0, behavior: 'smooth' });
    showToast('📊 Painel Operacional AgroClima Ativo');
  } else if (sectionId === 'properties') {
    openPropertiesView();
  } else if (sectionId === 'datascience') {
    openDataScienceModal();
  } else if (sectionId === 'alerts-history') {
    openAlertsHistorySection();
  } else if (sectionId === 'reports') {
    openReportsModal();
  } else if (sectionId === 'settings') {
    openSettingsModal();
  }
}

/**
 * Ação para a seção 'Properties'
 */
function openPropertiesView() {
  const farmSection = document.querySelector('.farm-section');
  if (farmSection) {
    farmSection.scrollIntoView({ behavior: 'smooth', block: 'start' });
    // Destaque visual suave
    farmSection.style.transition = 'filter 0.3s';
    farmSection.style.filter = 'drop-shadow(0 0 15px rgba(16, 185, 129, 0.6))';
    setTimeout(() => { farmSection.style.filter = 'none'; }, 1000);
  }
  showToast(`🌾 ${farmsCache.length} Propriedade(s) monitorada(s) via satélite`);
}

/**
 * Modal e Ação: Data Science (NDVI, GIS, Modelos Preditivos)
 */
function openDataScienceModal() {
  const currentFarm = farmsCache.find(f => f.id === activeFarmId) || { name: 'Talhão A-12', crop: 'Soja' };
  openFeatureModal({
    icon: '🛰️',
    title: 'Data Science & Agronomia GIS',
    badge: 'SENTINEL-2 & AI',
    html: `
      <p>Módulo analítico de visão computacional e índices de vegetação por satélite de órbita baixa para <strong>${currentFarm.name}</strong> (${currentFarm.crop}).</p>
      
      <div class="feature-grid-cards">
        <div class="feature-box">
          <div class="feature-box-title">🌿 Vigor Vegetativo (NDVI)</div>
          <div class="feature-box-desc">Média atual de <strong>0.78</strong>. Biomassa saudável e sem estresse hídrico severo detectado nos últimos 5 dias.</div>
        </div>
        <div class="feature-box">
          <div class="feature-box-title">🧪 Umidade em Profundidade</div>
          <div class="feature-box-desc">Camada 0-25cm com retenção de <strong>64%</strong>. Trafegabilidade liberada para tratores de esteira e pulverizadores.</div>
        </div>
        <div class="feature-box">
          <div class="feature-box-title">📐 Zoneamento de Talhões</div>
          <div class="feature-box-desc">Taxa variável (VRT) gerada para adubação nitrogenada com economia estimada em 14.2%.</div>
        </div>
        <div class="feature-box">
          <div class="feature-box-title">🤖 Machine Learning Meteo</div>
          <div class="feature-box-desc">Calibração local com dados de estação automática (precisão de 94.6% em rajadas).</div>
        </div>
      </div>
    `
  });
}

/**
 * Modal e Ação: Reports (Exportação de Laudos, Histórico e PDF)
 */
function openReportsModal() {
  const currentFarm = farmsCache.find(f => f.id === activeFarmId) || { name: 'Fazenda Ativa' };
  openFeatureModal({
    icon: '📄',
    title: 'Relatórios Agronômicos & Exportação',
    badge: 'AUDITORIA & SEGURO',
    html: `
      <p>Emissão de laudos meteorológicos certificados para fins de seguro agrícola, crédito rural (Pronaf/ABC) e histórico de pulverizações.</p>
      
      <div class="feature-grid-cards">
        <div class="feature-box" style="cursor: pointer;" onclick="downloadMockReport('pdf')">
          <div class="feature-box-title">📑 Laudo Operacional PDF</div>
          <div class="feature-box-desc">Histórico completo das últimas 72 horas com registro de deriva e janelas de vento. <em>Clique para gerar</em>.</div>
        </div>
        <div class="feature-box" style="cursor: pointer;" onclick="downloadMockReport('csv')">
          <div class="feature-box-title">📊 Planilha de Dados Brutos (CSV)</div>
          <div class="feature-box-desc">Temperaturas horárias, radiação e precipitação para importação em ERPs agrícolas.</div>
        </div>
      </div>
      <div style="background: rgba(16, 185, 129, 0.1); border: 1px solid rgba(52, 211, 153, 0.3); padding: 10px 14px; border-radius: 8px; font-size: 12px; color: #a7f3d0;">
        📌 Os relatórios utilizam carimbo de tempo inviolável de acordo com os dados oficiais Open-Meteo.
      </div>
    `
  });
}

/**
 * Modal e Ação: Settings (Configuração de Alertas Telegram, Unidades e Conta)
 */
function openSettingsModal() {
  openFeatureModal({
    icon: '⚙️',
    title: 'Configurações do Produtor',
    badge: 'SISTEMA & RPA',
    html: `
      <div style="display: flex; flex-direction: column; gap: 14px;">
        <div class="form-group" style="margin-bottom: 0;">
          <label>Notificações Instantâneas (Telegram / WhatsApp)</label>
          <input type="text" value="@agroclima_bot conectado (Chat ID: 94827104)" readonly style="color: #34d399; font-weight: 600;">
        </div>
        <div class="form-group" style="margin-bottom: 0;">
          <label>Limite Crítico de Vento para Deriva (km/h)</label>
          <input type="number" id="settingWindThreshold" value="20.0" step="0.5" style="width: 100%;">
        </div>
        <div class="form-group" style="margin-bottom: 0;">
          <label>Limite Crítico de Precipitação Diária (mm)</label>
          <input type="number" id="settingRainThreshold" value="30.0" step="1" style="width: 100%;">
        </div>
        <div style="display: flex; justify-content: flex-end; margin-top: 4px;">
          <button type="button" class="btn-primary" onclick="saveMockSettings()" style="padding: 8px 16px; font-size: 13px;">Salvar Preferências</button>
        </div>
      </div>
    `
  });
}

function saveMockSettings() {
  closeFeatureModal();
  showToast('⚙️ Preferências operacionais e limites salvos com sucesso!');
}

function downloadMockReport(type) {
  showToast(`📥 Gerando arquivo ${type.toUpperCase()} com dados meteorológicos da propriedade...`);
}

/**
 * Abre o modal genérico de funcionalidades
 */
function openFeatureModal({ icon, title, badge, html }) {
  const overlay = document.getElementById('featureModalOverlay');
  const iconEl = document.getElementById('featureModalIcon');
  const titleEl = document.getElementById('featureModalTitle');
  const badgeEl = document.getElementById('featureModalBadge');
  const bodyEl = document.getElementById('featureModalBody');

  if (iconEl) iconEl.textContent = icon;
  if (titleEl) titleEl.textContent = title;
  if (badgeEl) badgeEl.textContent = badge;
  if (bodyEl) bodyEl.innerHTML = html;
  if (overlay) overlay.style.display = 'flex';
}

function closeFeatureModal() {
  const overlay = document.getElementById('featureModalOverlay');
  if (overlay) overlay.style.display = 'none';
}

/**
 * Exibe notificação toast flutuante no canto inferior
 */
function showToast(message, icon = '💡') {
  const toast = document.getElementById('toastNotification');
  const toastMsg = document.getElementById('toastMessage');
  const toastIcon = document.getElementById('toastIcon');

  if (!toast || !toastMsg) return;

  toastMsg.textContent = message;
  if (toastIcon) toastIcon.textContent = icon;

  toast.classList.add('show');
  clearTimeout(toast._timer);
  toast._timer = setTimeout(() => {
    toast.classList.remove('show');
  }, 3500);
}

// Controle de Abertura / Fechamento da Sidebar no Mobile (Menu Drawer)
function toggleSidebar(forceState) {
  if (!mainSidebar) return;
  const shouldOpen = forceState !== undefined ? forceState : !mainSidebar.classList.contains('open');
  if (shouldOpen) {
    mainSidebar.classList.add('open');
    if (sidebarBackdrop) sidebarBackdrop.classList.add('active');
  } else {
    mainSidebar.classList.remove('open');
    if (sidebarBackdrop) sidebarBackdrop.classList.remove('active');
  }
}

// Botão de Atualização Manual
btnRefresh.onclick = () => {
  if (activeFarmId) {
    loadFarmReport(activeFarmId);
    showToast('🔄 Atualizando modelos meteorológicos e satélite...');
  }
};

// Inicialização da Aplicação ao carregar o HTML
document.addEventListener('DOMContentLoaded', () => {
  checkSession();

  // Relógio com atualização periódica
  setInterval(() => {
    if (clockDisplay) {
      const now = new Date();
      const hours = String(now.getHours()).padStart(2, '0');
      const mins = String(now.getMinutes()).padStart(2, '0');
      clockDisplay.textContent = `${hours}:${mins} • Horário de Campo`;
    }
  }, 30000);
});

// =====================================================================
// 💳 GESTÃO DE PLANOS, CHECKOUT E UPGRADE DE ASSINATURA (SAAS)
// =====================================================================
const billingModalOverlay = document.getElementById('billingModalOverlay');
const pricingGrid = document.getElementById('pricingGrid');
const checkoutPixPanel = document.getElementById('checkoutPixPanel');
const checkoutInstructions = document.getElementById('checkoutInstructions');
const pixCodeInput = document.getElementById('pixCodeInput');

let currentActivePaymentId = null;

/**
 * Abre o modal de faturamento e busca os planos atualizados na API.
 */
async function openBillingModal() {
  if (!billingModalOverlay) return;
  billingModalOverlay.style.display = 'flex';
  if (checkoutPixPanel) checkoutPixPanel.style.display = 'none';

  try {
    const plans = await authFetch('/api/billing/plans');
    renderPricingGrid(plans);
  } catch (err) {
    console.error('Erro ao carregar vitrine de planos:', err);
    showToast('Não foi possível carregar os planos no momento.', 'error');
  }
}

/**
 * Fecha o modal de faturamento.
 */
function closeBillingModal() {
  if (billingModalOverlay) billingModalOverlay.style.display = 'none';
}

/**
 * Renderiza os cards de planos na grade visual.
 */
function renderPricingGrid(plans) {
  if (!pricingGrid) return;
  pricingGrid.innerHTML = '';

  const userPlan = currentUser ? currentUser.planId : 'free';

  plans.forEach(plan => {
    const isCurrent = userPlan === plan.id;
    const isPro = plan.id === 'pro';

    const card = document.createElement('div');
    card.className = `pricing-card ${isPro ? 'featured' : ''}`;

    let badgeHtml = '';
    if (isPro) {
      badgeHtml = `<div class="pricing-badge-popular">Mais Popular</div>`;
    }

    const channelsText = plan.allowed_channels.includes('whatsapp')
      ? 'Alertas WhatsApp + Telegram + E-mail'
      : (plan.allowed_channels.includes('telegram') ? 'Alertas Telegram + E-mail' : 'Acesso Painel Web');

    card.innerHTML = `
      ${badgeHtml}
      <div>
        <div class="pricing-title">${plan.name}</div>
        <div class="pricing-price">${plan.price_formatted}</div>
        <div class="pricing-desc">${plan.description}</div>
        <ul class="pricing-features">
          <li><span class="check">✓</span> Até <strong>${plan.max_farms}</strong> propriedades</li>
          <li><span class="check">✓</span> ${channelsText}</li>
          <li><span class="check">✓</span> Modelos de Pulverização & Vento</li>
          <li><span class="check">✓</span> Histórico e Previsão de 7 dias</li>
        </ul>
      </div>
      <div>
        <button class="btn-plan-action ${isCurrent ? 'current' : 'upgrade'}" 
                onclick="${isCurrent ? '' : `initiateCheckout('${plan.id}')`}">
          ${isCurrent ? 'Plano Atual' : (plan.price_cents === 0 ? 'Plano Gratuito' : 'Fazer Upgrade')}
        </button>
      </div>
    `;

    pricingGrid.appendChild(card);
  });
}

/**
 * Inicia o checkout PIX ao clicar em fazer upgrade.
 */
async function initiateCheckout(planId) {
  showLoading(true, 'Gerando cobrança instantânea via Pix...');
  try {
    const res = await authFetch('/api/billing/checkout', {
      method: 'POST',
      body: JSON.stringify({
        plan_id: planId,
        payment_method: 'pix',
        phone_number: '+5561999999999',
      }),
    });

    currentActivePaymentId = res.payment_id;

    if (checkoutPixPanel) {
      checkoutPixPanel.style.display = 'block';
      checkoutInstructions.textContent = res.instructions;
      pixCodeInput.value = res.pix_code;

      const qrContainer = document.getElementById('pixQrCodeContainer');
      const qrImg = document.getElementById('pixQrCodeImg');
      if (qrContainer && qrImg) {
        if (res.pix_qr_base64) {
          qrImg.src = `data:image/png;base64,${res.pix_qr_base64}`;
          qrContainer.style.display = 'block';
        } else {
          qrContainer.style.display = 'none';
        }
      }

      checkoutPixPanel.scrollIntoView({ behavior: 'smooth' });
    }

    showToast(`Cobrança Pix gerada com sucesso para o ${res.plan_name}!`, 'info');
  } catch (err) {
    showToast(`Erro ao iniciar checkout: ${err.message}`, 'error');
  } finally {
    showLoading(false);
  }
}

/**
 * Copia a chave Pix copia e cola para a área de transferência.
 */
function copyPixCode() {
  if (!pixCodeInput) return;
  pixCodeInput.select();
  navigator.clipboard.writeText(pixCodeInput.value).then(() => {
    showToast('📋 Chave Pix copiada para a área de transferência!', 'info');
  }).catch(() => {
    showToast('Chave Pix selecionada. Pressione Ctrl+C para copiar.', 'info');
  });
}

/**
 * Simula a confirmação imediata do pagamento (para demonstrações e testes rápidos).
 */
async function simulateConfirmPayment() {
  if (!currentActivePaymentId) {
    showToast('Nenhuma transação ativa para confirmação.', 'error');
    return;
  }

  showLoading(true, 'Verificando liquidação do Pix junto ao Banco Central...');
  try {
    const res = await authFetch(`/api/billing/confirm-test-payment/${currentActivePaymentId}`, {
      method: 'POST',
    });

    if (res.success) {
      showToast('🎉 Pagamento aprovado! Seu plano foi atualizado com sucesso.', 'info');
      closeBillingModal();

      // Atualiza o perfil logado no frontend
      if (currentUser) {
        currentUser.planId = res.new_plan_id;
        currentUser.planName = res.new_plan_id === 'pro' ? 'Produtor Pro' : 'Agro Enterprise';
        currentUser.maxFarms = res.new_plan_id === 'pro' ? 5 : 999;

        localStorage.setItem(USER_KEY, JSON.stringify(currentUser));
        updateUserInterface();
        loadFarms();
      }
    }
  } catch (err) {
    showToast(`Falha na confirmação: ${err.message}`, 'error');
  } finally {
    showLoading(false);
  }
}

/**
 * =====================================================================
 * 🧭 NAVEGAÇÃO ENTRE MÓDULOS E ROTAS DA SIDEBAR (SPA ROUTER)
 * =====================================================================
 * 💡 FUNCIONAMENTO TÉCNICO (ROTEAMENTO SINGLE PAGE APPLICATION):
 * - O que é uma SPA (Single Page Application)?
 *   A aplicação carrega um único documento HTML base e atualiza a interface dinamicamente
 *   sem necessidade de recarregar a página por completo a cada interação do usuário.
 * - Quando o usuário aciona uma seção do menu lateral ('Reports', 'Properties', etc.):
 *   1. Interrompe a navegação HTTP padrão do link via `event.preventDefault()`.
 *   2. Atualiza os estilos visuais alterando a classe CSS `.active` para destacar o item selecionado.
 *   3. Dispara a renderização do modal correspondente ou executa a rolagem suave até a seção requerida.
 */
function navigateSection(sectionName, event) {
  if (event) event.preventDefault();

  // 1. Remove a luz de seleção de todos os botões do menu lateral
  document.querySelectorAll('.sidebar-nav .nav-item').forEach(item => {
    item.classList.remove('active');
  });

  // 2. Acende a luz de seleção apenas no botão que acabou de ser clicado
  const activeLink = document.getElementById(
    sectionName === 'dashboard' ? 'navDashboard' :
    sectionName === 'properties' ? 'navProperties' :
    sectionName === 'datascience' ? 'navDataScience' :
    sectionName === 'alerts-history' ? 'navAlertsHistory' :
    sectionName === 'reports' ? 'navReports' :
    sectionName === 'settings' ? 'navSettings' : 'navDashboard'
  );
  if (activeLink) activeLink.classList.add('active');

  // 3. Executa a ação exata da tela solicitada
  switch (sectionName) {
    case 'dashboard':
      window.scrollTo({ top: 0, behavior: 'smooth' }); // Rola até o topo da tela
      break;

    case 'properties':
      openFarmModal(); // Abre o modal de cadastrar nova fazenda
      break;

    case 'alerts-history':
      openAlertsHistorySection(); // Rola e abre o histórico de alertas do PostgreSQL
      break;

    case 'reports':
      openReportsModule(); // Abre a Central de Relatórios e Laudos em PDF
      break;

    case 'datascience':
      openDataScienceModule(); // Abre o modal de sensoriamento remoto de satélite (NDVI)
      break;

    case 'settings':
      openSettingsModule(); // Abre as configurações de conta e limiares operacionais
      break;

    default:
      window.scrollTo({ top: 0, behavior: 'smooth' });
  }
}

/**
 * Abre o modal interativo da Central de Relatórios & Laudos Técnicos (Reports).
 * Permite baixar o Laudo Oficial em PDF ou consultar relatórios de safra.
 */
function openReportsModule() {
  const modal = document.getElementById('featureModalOverlay');
  const title = document.getElementById('featureModalTitle');
  const icon = document.getElementById('featureModalIcon');
  const badge = document.getElementById('featureModalBadge');
  const body = document.getElementById('featureModalBody');

  if (!modal || !title || !body) return;

  icon.textContent = '📄';
  title.textContent = 'Central de Laudos & Relatórios Técnicos';
  badge.textContent = 'DISPONÍVEL';
  badge.style.background = 'rgba(52, 211, 153, 0.2)';
  badge.style.color = '#34d399';
  badge.style.border = '1px solid rgba(52, 211, 153, 0.4)';

  const activeFarm = farmsCache.find(f => f.id === activeFarmId) || { name: 'Sua Propriedade', crop: 'Geral' };

  body.innerHTML = `
    <div style="font-size: 13px; color: #cbd5e1; line-height: 1.6;">
      <p style="margin-bottom: 16px;">
        Emita laudos periciais e relatórios consolidados da propriedade <strong>${escapeHtml(activeFarm.name)}</strong> 
        para apresentação junto a seguradoras agrícolas (Proagro), instituições financeiras e auditorias de campo.
      </p>

      <div style="background: rgba(15, 23, 42, 0.8); border: 1px solid rgba(255, 255, 255, 0.1); border-radius: 12px; padding: 16px; margin-bottom: 16px;">
        <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px;">
          <div>
            <div style="font-weight: 700; color: #fff; font-size: 14px; display: flex; align-items: center; gap: 6px;">
              <span>📑</span> Laudo Executivo Agroclimático (A4)
            </div>
            <div style="font-size: 12px; color: #94a3b8; margin-top: 4px;">
              Previsão de 3 dias, análise de risco de deriva, estresse hídrico e carimbo técnico digital.
            </div>
          </div>
          <button class="btn-primary" onclick="closeFeatureModal(); handleDownloadPdfReport();" style="padding: 8px 16px; font-size: 13px; display: inline-flex; align-items: center; gap: 6px;">
            <span>⬇️</span> Baixar PDF Agora
          </button>
        </div>
      </div>

      <div style="background: rgba(15, 23, 42, 0.5); border: 1px dashed rgba(255, 255, 255, 0.15); border-radius: 12px; padding: 14px;">
        <div style="font-weight: 600; color: #94a3b8; font-size: 12px; margin-bottom: 6px; text-transform: uppercase;">
          Formatos Adicionais em Desenvolvimento:
        </div>
        <ul style="padding-left: 20px; font-size: 12px; color: #64748b; margin: 0;">
          <li>Planilha Detalhada de Balanço Hídrico (.XLSX / Excel)</li>
          <li>Exportação GeoJSON dos Talhões para Tratores e Piloto Automático</li>
        </ul>
      </div>
    </div>
  `;

  modal.style.display = 'flex';
}

/**
 * Abre o modal informativo de Data Science e Sensoriamento Remoto.
 */
function openDataScienceModule() {
  const modal = document.getElementById('featureModalOverlay');
  const title = document.getElementById('featureModalTitle');
  const icon = document.getElementById('featureModalIcon');
  const badge = document.getElementById('featureModalBadge');
  const body = document.getElementById('featureModalBody');

  if (!modal || !title || !body) return;

  icon.textContent = '🛰️';
  title.textContent = 'Data Science & Sensoriamento Remoto (NDVI)';
  badge.textContent = 'PRO FEATURE';
  badge.style.background = 'rgba(147, 51, 234, 0.2)';
  badge.style.color = '#c084fc';
  badge.style.border = '1px solid rgba(147, 51, 234, 0.4)';

  body.innerHTML = `
    <div style="font-size: 13px; color: #cbd5e1; line-height: 1.6;">
      <p style="margin-bottom: 14px;">
        O módulo de <strong>Data Science</strong> processa imagens ópticas dos satélites <em>Sentinel-2</em> e <em>Landsat 9</em> 
        para estimar biomassa, umidade foliar e o índice de vegetação NDVI com resolução espacial de até 10 metros.
      </p>
      <div style="text-align: center; margin: 12px 0;">
        <img src="/static/imagens/predictive_heatmap.jpg" alt="Mapa Preditivo" style="max-width: 100%; border-radius: 8px; border: 1px solid rgba(255,255,255,0.15);">
      </div>
      <p style="font-size: 12px; color: #94a3b8;">
        ✅ Cruzamento automático entre velocidade de vento em tempo real e mapa de vigor para otimização de defensivos.
      </p>
    </div>
  `;

  modal.style.display = 'flex';
}

/**
 * Abre o modal de configurações da conta e limiares operacionais.
 */
function openSettingsModule() {
  const modal = document.getElementById('featureModalOverlay');
  const title = document.getElementById('featureModalTitle');
  const icon = document.getElementById('featureModalIcon');
  const badge = document.getElementById('featureModalBadge');
  const body = document.getElementById('featureModalBody');

  if (!modal || !title || !body) return;

  icon.textContent = '⚙️';
  title.textContent = 'Configurações da Conta & Limiares Agronômicos';
  badge.textContent = 'ATIVO';
  badge.style.background = 'rgba(59, 130, 246, 0.2)';
  badge.style.color = '#93c5fd';
  badge.style.border = '1px solid rgba(59, 130, 246, 0.4)';

  const email = currentUser ? currentUser.email : 'demo@agroclima.com';
  const name = currentUser ? currentUser.name : 'Produtor Rural';

  body.innerHTML = `
    <div style="font-size: 13px; color: #cbd5e1; line-height: 1.6;">
      <div style="margin-bottom: 12px;">
        <label style="color: #94a3b8; font-size: 11px; text-transform: uppercase;">Usuário Autenticado:</label>
        <div style="font-weight: 700; color: #fff;">${escapeHtml(name)} (${escapeHtml(email)})</div>
      </div>
      <div style="margin-bottom: 14px;">
        <label style="color: #94a3b8; font-size: 11px; text-transform: uppercase;">Limiares Operacionais de Campo:</label>
        <ul style="padding-left: 20px; font-size: 12px; color: #94a3b8; margin-top: 4px;">
          <li>Alerta de Vento (Deriva de Pulverização): <strong>≥ 20.0 km/h</strong></li>
          <li>Alerta de Chuva Excessiva (Trafegabilidade): <strong>≥ 30.0 mm</strong></li>
          <li>Risco de Geada / Frio: <strong>≤ 3.0 °C</strong></li>
          <li>Estresse Térmico por Calor: <strong>≥ 35.0 °C</strong></li>
        </ul>
      </div>
      <p style="font-size: 11px; color: #64748b;">
        Para alterar os limiares agronômicos personalizados por cultura ou talhão, configure o arquivo <code>.env</code> ou consulte o plano Enterprise.
      </p>
    </div>
  `;

  modal.style.display = 'flex';
}

/**
 * Fecha o modal de funcionalidades (Feature Modal).
 */
function closeFeatureModal() {
  const modal = document.getElementById('featureModalOverlay');
  if (modal) modal.style.display = 'none';
}

/**
 * =====================================================================
 * 🛡️ MÓDULO DE HISTÓRICO CORPORATIVO DE ALERTAS (POSTGRESQL)
 * =====================================================================
 */

/**
 * Abre e rola suavemente até a seção de histórico de alertas a partir da sidebar.
 */
function openAlertsHistorySection() {
  const panel = document.getElementById('alertsHistoryPanel');
  const btnText = document.getElementById('btnToggleAlertHistoryText');
  if (panel) {
    panel.style.display = 'block';
    if (btnText) btnText.textContent = 'Ocultar Histórico';
  }
  const wrapper = document.getElementById('alertsSectionWrapper');
  if (wrapper) {
    wrapper.scrollIntoView({ behavior: 'smooth', block: 'start' });
    wrapper.style.transition = 'filter 0.3s';
    wrapper.style.filter = 'drop-shadow(0 0 15px rgba(239, 68, 68, 0.4))';
    setTimeout(() => { wrapper.style.filter = 'none'; }, 1000);
  }
  loadAlertsHistory();
}

/**
 * Alterna a visibilidade do painel de histórico de alertas na dashboard.
 */
function toggleAlertsHistoryView() {
  const panel = document.getElementById('alertsHistoryPanel');
  const btnText = document.getElementById('btnToggleAlertHistoryText');
  if (!panel) return;

  if (panel.style.display === 'none' || panel.style.display === '') {
    panel.style.display = 'block';
    if (btnText) btnText.textContent = 'Ocultar Histórico';
    loadAlertsHistory();
  } else {
    panel.style.display = 'none';
    if (btnText) btnText.textContent = 'Ver Histórico Corporativo';
  }
}

/**
 * Carrega a listagem de alertas persistidos no banco de dados via GET /api/alerts/history.
 */
async function loadAlertsHistory() {
  const tbody = document.getElementById('alertsHistoryTableBody');
  const counterBadge = document.getElementById('navAlertsCounter');
  if (!tbody) return;

  tbody.innerHTML = `
    <tr>
      <td colspan="6" style="padding: 20px; text-align: center; color: #94a3b8;">
        <span>🔄 Consultando histórico persistido no banco PostgreSQL...</span>
      </td>
    </tr>
  `;

  try {
    const records = await authFetch('/api/alerts/history?limit=50');
    if (!Array.isArray(records) || records.length === 0) {
      tbody.innerHTML = `
        <tr>
          <td colspan="6" style="padding: 24px; text-align: center; color: #64748b;">
            <div style="font-size: 24px; margin-bottom: 6px;">🍃</div>
            Nenhum alerta crítico ou de atenção registrado no histórico até o momento.<br>
            <span style="font-size: 11px; color: #94a3b8;">As condições climáticas das suas fazendas estão dentro da normalidade operacional.</span>
          </td>
        </tr>
      `;
      if (counterBadge) counterBadge.style.display = 'none';
      return;
    }

    if (counterBadge) {
      counterBadge.textContent = records.length;
      counterBadge.style.display = 'inline-block';
    }

    tbody.innerHTML = '';
    records.forEach((item) => {
      const tr = document.createElement('tr');
      tr.style.borderBottom = '1px solid rgba(255, 255, 255, 0.05)';
      tr.style.transition = 'background 0.2s';
      tr.onmouseenter = () => { tr.style.background = 'rgba(255, 255, 255, 0.03)'; };
      tr.onmouseleave = () => { tr.style.background = 'transparent'; };

      const isCritical = item.severity === 'CRÍTICO';
      const badgeColor = isCritical
        ? 'background: rgba(239, 68, 68, 0.2); color: #fca5a5; border: 1px solid rgba(239, 68, 68, 0.4);'
        : 'background: rgba(245, 158, 11, 0.2); color: #fde68a; border: 1px solid rgba(245, 158, 11, 0.4);';

      const msgsHtml = (item.messages || [])
        .map(m => `<div style="margin-bottom: 2px;">• ${escapeHtml(m)}</div>`)
        .join('');

      tr.innerHTML = `
        <td style="padding: 10px 8px; font-weight: 600; color: #f1f5f9; white-space: nowrap;">
          📅 ${item.forecast_date}
        </td>
        <td style="padding: 10px 8px; color: #38bdf8; font-weight: 500;">
          🌾 ${escapeHtml(item.farm_name)}
        </td>
        <td style="padding: 10px 8px; white-space: nowrap;">
          <span style="display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 11px; font-weight: 700; ${badgeColor}">
            ${isCritical ? '🚨 ' : '⚠️ '}${item.severity}
          </span>
        </td>
        <td style="padding: 10px 8px; color: #e2e8f0; font-size: 12px; line-height: 1.4;">
          ${msgsHtml || 'Condição de atenção registrada.'}
        </td>
        <td style="padding: 10px 8px; color: #94a3b8; font-size: 11px; white-space: nowrap;">
          📡 ${escapeHtml(item.dispatched_channels)}
        </td>
        <td style="padding: 10px 8px; color: #64748b; font-size: 11px; white-space: nowrap;">
          ⏱️ ${item.sent_at_str}
        </td>
      `;
      tbody.appendChild(tr);
    });

  } catch (err) {
    tbody.innerHTML = `
      <tr>
        <td colspan="6" style="padding: 20px; text-align: center; color: #f87171;">
          ⚠️ Erro ao consultar histórico: ${escapeHtml(err.message)}
        </td>
      </tr>
    `;
  }
}

/**
 * =====================================================================
 * 📄 DOWNLOAD AUTOMATIZADO DO LAUDO AGRONÔMICO EXECUTIVO (PDF)
 * =====================================================================
 * 💡 EXPLICAÇÃO PARA LEIGOS:
 * Como funciona o download de um arquivo gerado em tempo real pelo navegador:
 * 1. O produtor clica no botão "Laudo Técnico (PDF)".
 * 2. O botão muda para "⏳ Gerando Laudo..." e fica travado temporariamente para
 *    evitar que o usuário clique 10 vezes seguidas.
 * 3. O JavaScript busca o "Crachá Digital" (Token JWT) guardado no navegador e chama
 *    a rota secreta '/api/report/pdf' em segundo plano.
 * 4. O backend em Python desenha o PDF e cospe uma montanha de bytes (0s e 1s).
 * 5. O JavaScript transforma esses bytes em um "Blob" (um arquivo virtual na memória).
 * 6. Cria um link invisível na página e aperta "salvar como" de forma automática!
 * 7. O arquivo vai direto para a pasta 'Downloads' do computador do fazendeiro.
 */
async function handleDownloadPdfReport() {
  const btn = document.getElementById('btnDownloadPdf');
  const originalText = btn ? btn.innerHTML : '';

  try {
    // 1. Validação de segurança: se nenhuma fazenda estiver ativa, não há o que emitir
    if (!activeFarmId) {
      showToast('Nenhuma propriedade selecionada para emitir o laudo.', 'warning');
      return;
    }

    // 2. Feedback visual imediato: desabilita o botão e mostra ícone de ampulheta
    if (btn) {
      btn.disabled = true;
      btn.innerHTML = '<span>⏳</span> <span>Gerando Laudo...</span>';
    }

    showToast('Gerando laudo técnico oficial em PDF...', 'info');

    // 3. Monta a URL com o ID da fazenda selecionada e o Token JWT de autorização do localStorage
    const token = localStorage.getItem(TOKEN_KEY);
    const url = `/api/report/pdf?farm_id=${encodeURIComponent(activeFarmId)}`;

    const response = await fetch(url, {
      method: 'GET',
      headers: {
        'Authorization': token ? `Bearer ${token}` : ''
      }
    });

    // 4. Se o servidor der erro (ex: 401 sem permissão ou 502 satélite fora do ar)
    if (!response.ok) {
      let errDetail = 'Falha ao gerar o documento PDF.';
      try {
        const errJson = await response.json();
        errDetail = errJson.detail || errDetail;
      } catch (_) {}
      throw new Error(errDetail);
    }

    // 5. Descobre o nome do arquivo enviado pelo Python (ex: 'Laudo_AgroClima_Fazenda_Modelo.pdf')
    const disposition = response.headers.get('Content-Disposition');
    let filename = 'Laudo_AgroClima.pdf';
    if (disposition && disposition.indexOf('filename=') !== -1) {
      const matches = /filename[^;=\n]*=((['"]).*?\2|[^;\n]*)/.exec(disposition);
      if (matches != null && matches[1]) {
        filename = matches[1].replace(/['"]/g, '');
      }
    }

    // 6. Converte o fluxo binário em um arquivo virtual (Blob)
    const blob = await response.blob();
    const blobUrl = window.URL.createObjectURL(blob);

    // 7. Simula um clique de mouse automático para salvar o arquivo no computador
    const a = document.createElement('a');
    a.href = blobUrl;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    // Limpa a memória temporária do navegador
    window.URL.revokeObjectURL(blobUrl);

    showToast('Laudo em PDF exportado com sucesso!', 'success');

  } catch (error) {
    console.error('Erro ao baixar laudo PDF:', error);
    showToast(`Erro ao gerar PDF: ${error.message}`, 'error');
  } finally {
    // 8. Restaura o botão ao estado original (ativo e pronto para novo clique)
    if (btn) {
      btn.disabled = false;
      btn.innerHTML = originalText;
    }
  }
}


