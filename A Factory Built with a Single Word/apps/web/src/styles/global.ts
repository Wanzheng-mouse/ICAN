import { createGlobalStyle } from 'antd-style';
import './tokens.css';
import './layout.css';
import './workspace.css';

export const GlobalStyle = createGlobalStyle`
  html,
  body,
  #root {
    min-height: 100%;
    margin: 0;
    padding: 0;
    background: var(--shell-bg);
    color: var(--shell-text-primary);
    font-family: var(--font-sans);
    font-size: 14px;
    line-height: var(--lh-body);
    text-rendering: optimizeLegibility;
    -webkit-font-smoothing: antialiased;
  }

  * { box-sizing: border-box; }

  body {
    overflow-x: hidden;
    transition: background-color 180ms ease, color 180ms ease;
  }

  ::selection {
    background: rgba(181, 131, 95, 0.22);
    color: var(--shell-text-primary);
  }

  :focus-visible {
    outline: 2px solid var(--shell-primary);
    outline-offset: 3px;
  }

  .ant-btn:focus-visible,
  .ant-input:focus-visible,
  .ant-input-affix-wrapper:has(input:focus-visible),
  .ant-select-focused .ant-select-selector,
  [role='button']:focus-visible,
  a:focus-visible {
    outline: none;
    box-shadow: var(--focus-ring) !important;
  }

  a {
    color: var(--shell-primary);
    text-underline-offset: 3px;
  }

  button,
  input,
  textarea,
  select {
    font: inherit;
  }

  ::-webkit-scrollbar {
    width: 8px;
    height: 8px;
  }
  ::-webkit-scrollbar-track { background: transparent; }
  ::-webkit-scrollbar-thumb {
    border: 2px solid transparent;
    border-radius: 999px;
    background: var(--scroll-thumb);
    background-clip: padding-box;
  }
  ::-webkit-scrollbar-thumb:hover { background-color: var(--scroll-thumb-hover); }

  .flex { display: flex; }
  .flex-center { display: flex; align-items: center; justify-content: center; }
  .flex-between { display: flex; align-items: center; justify-content: space-between; }
  .flex-col { display: flex; flex-direction: column; }
  .gap-8 { gap: 8px; }
  .gap-12 { gap: 12px; }
  .gap-16 { gap: 16px; }
  .gap-24 { gap: 24px; }

  .num-font {
    font-family: var(--font-mono);
    font-variant-numeric: tabular-nums;
    letter-spacing: -0.02em;
  }

  .status-dot {
    display: inline-block;
    width: 8px;
    height: 8px;
    margin-right: 6px;
    border-radius: 50%;
    vertical-align: middle;
  }
  .status-dot.success { background: var(--color-success); box-shadow: 0 0 0 3px rgba(78, 140, 110, 0.18); }
  .status-dot.warning { background: var(--color-warning); box-shadow: 0 0 0 3px rgba(201, 150, 76, 0.18); }
  .status-dot.error { background: var(--color-danger); box-shadow: 0 0 0 3px rgba(190, 97, 86, 0.18); }
  .status-dot.info { background: var(--color-info); box-shadow: 0 0 0 3px rgba(107, 136, 150, 0.18); }
  .status-dot.running {
    background: var(--color-success);
    animation: ican-status-pulse 1.8s infinite;
  }

  @keyframes ican-status-pulse {
    0% { box-shadow: 0 0 0 0 rgba(78, 140, 110, 0.42); }
    70% { box-shadow: 0 0 0 7px rgba(78, 140, 110, 0); }
    100% { box-shadow: 0 0 0 0 rgba(78, 140, 110, 0); }
  }

  html[data-theme='dark'] .section-card,
  html[data-theme='dark'] .notif-card,
  html[data-theme='dark'] .ant-card,
  html[data-theme='dark'] .account-main,
  html[data-theme='dark'] .account-sidebar {
    color: var(--shell-text-primary);
    background: var(--card-bg) !important;
    border-color: var(--card-border) !important;
  }

  html[data-theme='dark'] .section-title,
  html[data-theme='dark'] .search-title,
  html[data-theme='dark'] .notif-title,
  html[data-theme='dark'] .page-header-title {
    color: var(--shell-text-primary);
  }

  @media (prefers-reduced-motion: reduce) {
    html:focus-within { scroll-behavior: auto; }
    *, *::before, *::after {
      scroll-behavior: auto !important;
      animation-duration: 0.01ms !important;
      animation-iteration-count: 1 !important;
      transition-duration: 0.01ms !important;
    }
  }
`;
