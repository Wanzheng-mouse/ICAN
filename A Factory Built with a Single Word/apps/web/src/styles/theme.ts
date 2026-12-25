import { theme as antdTheme, type ThemeConfig } from 'antd';

/**
 * Ant Design 主题 — 柔和淡暖燕麦与雾化暖陶风格
 */
export type ThemeMode = 'light' | 'dark' | 'system';

export function createTheme(mode: ThemeMode): ThemeConfig {
  const resolvedMode = mode === 'system'
    ? (window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light')
    : mode;
  const dark = resolvedMode === 'dark';
  return {
    algorithm: dark ? antdTheme.darkAlgorithm : antdTheme.defaultAlgorithm,
    token: {
      colorPrimary: '#b5835f',
      colorInfo: '#6b8896',
      colorSuccess: '#4e8c6e',
      colorWarning: '#c9964c',
      colorError: '#be6156',
      colorLink: '#a2704e',
      colorLinkHover: '#8d5e40',
      colorTextBase: dark ? '#f6efe7' : '#2f2620',
      colorBgBase: dark ? '#211c17' : '#ffffff',
      colorBgLayout: dark ? '#171310' : '#faf6f0',
      colorBorder: dark ? '#3d332a' : '#e9e0d4',
      colorBorderSecondary: dark ? '#352c24' : '#f1e9de',
      borderRadius: 12,
      borderRadiusLG: 18,
      controlHeight: 40,
      controlHeightLG: 46,
      fontSize: 14,
      boxShadowSecondary: '0 20px 54px rgba(78, 56, 38, 0.12)',
      fontFamily:
        "Inter, 'Noto Sans SC', 'Microsoft YaHei', system-ui, -apple-system, 'PingFang SC', 'Segoe UI', sans-serif",
      wireframe: false,
    },
    components: {
      Button: {
        primaryShadow: '0 8px 18px rgba(162, 112, 78, 0.2)',
        defaultShadow: 'none',
        borderRadius: 10,
        fontWeight: 560,
      },
      Card: { headerBg: 'transparent', borderRadiusLG: 18, paddingLG: 20 },
      Menu: {
        itemBg: 'transparent',
        subMenuItemBg: 'transparent',
        itemSelectedBg: dark ? '#3a2f26' : '#f5ede3',
        itemSelectedColor: dark ? '#f1d6be' : '#8d5e40',
        itemHoverBg: dark ? 'rgba(255,244,230,0.06)' : '#f8f2ea',
        itemColor: dark ? '#cbbdae' : '#685a4e',
        itemHoverColor: dark ? '#f6efe7' : '#2f2620',
        horizontalItemSelectedColor: '#fffaf4',
        horizontalItemHoverColor: '#fffaf4',
      },
      Layout: {
        headerBg: '#322923',
        bodyBg: dark ? '#171310' : '#faf6f0',
        siderBg: dark ? '#211c17' : '#fffdf9',
      },
      Table: {
        headerBg: dark ? '#2a231d' : '#f8f3ec',
        headerColor: dark ? '#f6efe7' : '#2f2620',
      },
      Tabs: { itemSelectedColor: '#8d5e40', inkBarColor: '#b5835f', horizontalItemGutter: 28 },
      Tag: { defaultBg: dark ? '#2d261f' : '#f4ede3' },
    },
  };
}

/** 默认主题，供非 React 场景复用。 */
export const theme = createTheme('light');
