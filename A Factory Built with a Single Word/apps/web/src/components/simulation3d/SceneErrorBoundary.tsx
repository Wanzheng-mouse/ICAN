import { Component, type ReactNode } from 'react';
import { Button } from 'antd';
import { ReloadOutlined } from '@ant-design/icons';

interface Props {
  children: ReactNode;
  onReset?: () => void;
}

interface State {
  hasError: boolean;
  message: string;
}

/**
 * ThreeSceneErrorBoundary — 捕获 WebGL / GLTF / Shader / Canvas 异常，
 * 显示明确错误提示而不是空白 Canvas。
 */
export class ThreeSceneErrorBoundary extends Component<Props, State> {
  state: State = { hasError: false, message: '' };

  static getDerivedStateFromError(error: unknown): State {
    const message = error instanceof Error ? error.message : String(error);
    return { hasError: true, message };
  }

  componentDidCatch(error: unknown, info: unknown): void {
    if (!import.meta.env.PROD) {
      // eslint-disable-next-line no-console
      console.error('[3D] Scene error:', error, info);
    }
  }

  private handleReset = (): void => {
    this.setState({ hasError: false, message: '' });
    this.props.onReset?.();
  };

  render(): ReactNode {
    if (this.state.hasError) {
      return (
        <div
          style={{
            width: '100%',
            height: '100%',
            minHeight: 560,
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            justifyContent: 'center',
            gap: 12,
            background: '#071426',
            borderRadius: 12,
            color: '#cbd5e1',
            fontFamily: 'inherit',
          }}
        >
          <div style={{ fontSize: 22, fontWeight: 700, color: '#fca5a5' }}>数字孪生场景加载失败</div>
          <div style={{ fontSize: 13, color: '#7c8db5', maxWidth: 480, textAlign: 'center' }}>
            {this.state.message}
          </div>
          <Button
            icon={<ReloadOutlined />}
            onClick={this.handleReset}
            style={{ marginTop: 8 }}
          >
            重新加载
          </Button>
        </div>
      );
    }
    return this.props.children;
  }
}

/** WebGL2 支持检测（返回 null 表示支持，否则返回错误信息） */
// eslint-disable-next-line react-refresh/only-export-components -- lightweight capability helper shared by the notice
export function checkWebGLSupport(): string | null {
  try {
    const canvas = document.createElement('canvas');
    const gl = canvas.getContext('webgl2') ?? canvas.getContext('webgl');
    if (!gl) return '当前浏览器不支持 WebGL，无法渲染 3D 数字孪生场景。';
    const debugInfo = (gl as WebGLRenderingContext).getExtension('WEBGL_debug_renderer_info');
    if (debugInfo) {
      const renderer = (gl as WebGLRenderingContext).getParameter(debugInfo.UNMASKED_RENDERER_WEBGL);
      if (renderer && /swiftshader|software|llvmpipe/i.test(String(renderer))) {
        // 软件渲染可用但较慢 — 允许渲染，仅提示
        return null;
      }
    }
    return null;
  } catch {
    return 'WebGL 初始化失败。';
  }
}

/** 浏览器 WebGL 支持提示条 */
export function WebGLSupportNotice({ onRetry }: { onRetry: () => void }) {
  const message = checkWebGLSupport();
  if (!message) return null;
  return (
    <div
      style={{
        position: 'absolute',
        inset: 0,
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
        gap: 10,
        background: '#071426',
        color: '#fca5a5',
        borderRadius: 12,
        zIndex: 5,
      }}
    >
      <div style={{ fontSize: 18, fontWeight: 700 }}>无法启动 3D 渲染</div>
      <div style={{ fontSize: 13, color: '#7c8db5' }}>{message}</div>
      <Button onClick={onRetry}>重新检测</Button>
    </div>
  );
}
