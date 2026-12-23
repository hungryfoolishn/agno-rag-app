import { create } from 'zustand'

/** 全局 UI 状态（仅跨页面交互状态，业务数据走 React Query 缓存） */
export const useUIStore = create((set) => ({
  siderCollapsed: false,
  toggleSider: () => set((s) => ({ siderCollapsed: !s.siderCollapsed })),
  // 右侧上下文面板：{ open, tab } tab: evidence|retrieval|execution|feedback
  contextPanel: { open: false, tab: 'evidence', run: null, highlightCitation: null },
  openContextPanel: (tab, run = null, highlightCitation = null) =>
    set({ contextPanel: { open: true, tab, run, highlightCitation } }),
  setContextTab: (tab) => set((s) => ({ contextPanel: { ...s.contextPanel, tab } })),
  closeContextPanel: () => set((s) => ({ contextPanel: { ...s.contextPanel, open: false } })),
  // 当前选中知识库（知识工作区贯穿）
  currentKbId: null,
  setCurrentKbId: (id) => set({ currentKbId: id }),
}))
