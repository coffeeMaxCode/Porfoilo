document.documentElement.classList.add('js-ready');

// 다크 / 라이트 테마 (선택은 localStorage에 저장)
const themeToggle = document.getElementById('themeToggle');
const themeColor = document.getElementById('themeColor');
const themeStatus = document.getElementById('themeStatus');

function syncTheme() {
  const isLight = document.documentElement.dataset.theme !== 'dark';
  const label = isLight ? '다크 모드로 전환' : '라이트 모드로 전환';
  if (themeToggle) {
    themeToggle.setAttribute('aria-label', label);
    themeToggle.setAttribute('title', label);
  }
  if (themeColor) themeColor.setAttribute('content', isLight ? '#ffffff' : '#141517');
  if (themeStatus) themeStatus.textContent = isLight ? 'LIGHT' : 'DARK';
}
syncTheme();

if (themeToggle) {
  themeToggle.addEventListener('click', () => {
    const next = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
    document.documentElement.dataset.theme = next;
    try {
      localStorage.setItem('portfolio-theme', next);
    } catch (e) {
      /* 저장이 막힌 환경에서는 세션 중에만 유지 */
    }
    syncTheme();
  });
}

// 이메일 주소 복사
const copyEmail = document.getElementById('copyEmail');
const copyFeedback = document.getElementById('copyFeedback');
let copyTimer;

if (copyEmail) {
  copyEmail.addEventListener('click', async () => {
    const value = copyEmail.dataset.copy || '';
    let copied = false;

    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(value);
        copied = true;
      } else {
        const field = document.createElement('textarea');
        field.value = value;
        field.setAttribute('readonly', '');
        field.style.position = 'fixed';
        field.style.opacity = '0';
        document.body.appendChild(field);
        field.select();
        copied = document.execCommand('copy');
        field.remove();
      }
    } catch (e) {
      copied = false;
    }

    copyEmail.classList.add('is-done');
    copyEmail.setAttribute('aria-label', copied ? '복사됨' : '이메일 주소 복사');
    if (copyFeedback) copyFeedback.textContent = copied ? '복사됨' : '복사 실패';

    window.clearTimeout(copyTimer);
    copyTimer = window.setTimeout(() => {
      copyEmail.classList.remove('is-done');
      copyEmail.setAttribute('aria-label', '이메일 주소 복사');
      if (copyFeedback) copyFeedback.textContent = '';
    }, 1800);
  });
}

const tabs = Array.from(document.querySelectorAll('[role="tab"]'));
const panels = Array.from(document.querySelectorAll('[role="tabpanel"]'));
const railItems = Array.from(document.querySelectorAll('.rail-item'));
const toTop = document.getElementById('toTop');
const validIds = tabs.map((tab) => tab.dataset.tab);

function panelFor(hash) {
  const id = hash.replace(/^#/, '');
  return validIds.includes(id) ? id : null;
}

function activateTab(id, { updateHash = false, scroll = true } = {}) {
  if (!validIds.includes(id)) return;

  tabs.forEach((tab) => {
    const active = tab.dataset.tab === id;
    tab.classList.toggle('is-active', active);
    tab.setAttribute('aria-selected', String(active));
    tab.tabIndex = active ? 0 : -1;
  });

  panels.forEach((panel) => {
    panel.hidden = panel.id !== id;
    if (panel.id === id) {
      panel.querySelectorAll('[data-reveal]').forEach((el) => el.classList.add('is-visible'));
    }
  });

  document.documentElement.dataset.activeTab = id;
  railItems.forEach((item) => item.classList.toggle('is-active', item.dataset.rail === id));

  if (updateHash && window.location.hash !== `#${id}`) {
    window.history.pushState(null, '', `#${id}`);
  }
  if (scroll) {
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }
}

// 탭 클릭
tabs.forEach((tab) => {
  tab.addEventListener('click', () => activateTab(tab.dataset.tab, { updateHash: true }));
});

// 키보드 좌우/홈/엔드 이동
const tabList = document.getElementById('tabList');
if (tabList) {
  tabList.addEventListener('keydown', (event) => {
    const current = tabs.findIndex((tab) => tab.classList.contains('is-active'));
    let next = current;

    if (event.key === 'ArrowRight') next = (current + 1) % tabs.length;
    else if (event.key === 'ArrowLeft') next = (current - 1 + tabs.length) % tabs.length;
    else if (event.key === 'Home') next = 0;
    else if (event.key === 'End') next = tabs.length - 1;
    else return;

    event.preventDefault();
    const target = tabs[next];
    activateTab(target.dataset.tab, { updateHash: true });
    target.focus();
  });
}

// 숫자 키 1–6으로 탭 바로 이동 (입력 중에는 동작하지 않음)
document.addEventListener('keydown', (event) => {
  if (event.altKey || event.ctrlKey || event.metaKey) return;
  const tag = document.activeElement && document.activeElement.tagName;
  if (tag === 'INPUT' || tag === 'TEXTAREA' || document.activeElement?.isContentEditable) return;

  const index = Number(event.key) - 1;
  if (!Number.isInteger(index) || index < 0 || index >= tabs.length) return;

  event.preventDefault();
  const target = tabs[index];
  activateTab(target.dataset.tab, { updateHash: true });
  target.focus();
});

// 새로고침/뒤로가기 시 해시 복원
window.addEventListener('hashchange', () => {
  const id = panelFor(window.location.hash);
  if (id) activateTab(id, { scroll: false });
});
window.addEventListener('popstate', () => {
  const id = panelFor(window.location.hash);
  if (id) activateTab(id, { scroll: false });
});
const initial = panelFor(window.location.hash) || 'home';
document.documentElement.dataset.activeTab = initial;
railItems.forEach((item) => item.classList.toggle('is-active', item.dataset.rail === initial));
if (initial !== 'home') activateTab(initial, { scroll: false });

// 스크롤 상태 (맨 위로 버튼)
function onScroll() {
  if (toTop) toTop.classList.toggle('is-visible', window.scrollY > window.innerHeight / 2);
}
window.addEventListener('scroll', onScroll, { passive: true });
onScroll();

if (toTop) {
  toTop.addEventListener('click', (event) => {
    event.preventDefault();
    window.scrollTo({ top: 0, behavior: 'smooth' });
  });
}

// 프로젝트 카테고리 필터 (표시만 담당, 데이터는 서버 렌더링)
const filterButtons = document.querySelectorAll('.filter-btn');
const cards = document.querySelectorAll('#projectGrid .project-card');
const emptyState = document.getElementById('emptyState');

filterButtons.forEach((button) => {
  button.addEventListener('click', () => {
    const filter = button.dataset.filter;

    filterButtons.forEach((item) => {
      const active = item === button;
      item.classList.toggle('is-active', active);
      item.setAttribute('aria-pressed', String(active));
    });

    let visible = 0;
    cards.forEach((card) => {
      const match = filter === '*' || card.dataset.categories.split(' ').includes(filter);
      card.classList.toggle('is-hidden', !match);
      if (match) visible += 1;
    });

    if (emptyState) emptyState.hidden = visible !== 0;
  });
});

// 첫 화면 진입 애니메이션 (다른 탭은 활성화 시 바로 표시)
const revealTargets = document.querySelectorAll('#home [data-reveal]');
if ('IntersectionObserver' in window) {
  const observer = new IntersectionObserver(
    (entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add('is-visible');
          observer.unobserve(entry.target);
        }
      });
    },
    { threshold: 0.12 },
  );
  revealTargets.forEach((target) => observer.observe(target));
} else {
  revealTargets.forEach((target) => target.classList.add('is-visible'));
}
