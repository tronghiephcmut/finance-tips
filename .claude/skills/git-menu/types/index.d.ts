export type IsOpen = boolean

declare module 'claude-code' {
  interface PluginState {
    'git-menu': { isOpen: IsOpen }
  }
}
