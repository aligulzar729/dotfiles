export type LogStatus = { name: string; total: number; pass: number; fail: number }

declare module 'claude-code' {
  interface PluginState {
    'decision-band': { logs: LogStatus[]; openFromAgents: string[] }
  }
}
