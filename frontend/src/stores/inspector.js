import { create } from 'zustand'

/** Execution Inspector 状态 */
export const useInspectorStore = create((set, get) => ({
  // { runId, observations: [], status, snapshot: null, liveOnly: true }
  currentRun: null,
  history: {},          // runId -> snapshot（缓存）
  pinnedRunId: null,    // 固定当前 Run（null=跟随最新）
  width: 460,           // 右栏宽度
  collapsed: false,
  fullscreen: false,
  tab: 'trace',         // trace | retrieval | evidence | config

  setActiveRun: (runId) => {
    const h = get().history[runId]
    set({ currentRun: h ? { runId, ...h, liveOnly: false } : { runId, observations: [], status: 'RUNNING', liveOnly: true } })
  },
  /** SSE 事件驱动的实时节点 */
  applyEvent: (ev) => {
    const cur = get().currentRun
    const pinned = get().pinnedRunId
    // 固定时新 Run 不覆盖，仅记录
    if (pinned && ev.run_id && ev.run_id !== pinned) return
    if (ev.type === 'run_started') {
      const cur2 = get().currentRun
      if (!cur2 || cur2.runId !== ev.run_id) set({ currentRun: { runId: ev.run_id, observations: [], status: 'RUNNING', liveOnly: true } })
      return
    }
    if (!cur || (ev.run_id && cur.runId !== ev.run_id)) return
    const obs = ev.observation
    if (obs && (ev.type.endsWith('_started') || ev.type.endsWith('_completed'))) {
      const list = [...cur.observations]
      const idx = list.findIndex((o) => o.observation_id === obs.observation_id)
      if (idx >= 0) list[idx] = { ...list[idx], ...obs }
      else list.push(obs)
      set({ currentRun: { ...cur, observations: list, liveOnly: true } })
      return
    }
    if (ev.type === 'run_failed' || ev.type === 'run_cancelled') {
      set({ currentRun: { ...cur, status: ev.type === 'run_failed' ? 'FAILED' : 'CANCELLED' } })
    }
  },
  /** Run 完成后用权威快照补齐 */
  applySnapshot: (snapshot) => {
    const runId = snapshot.id
    const cur = get().currentRun
    const pinned = get().pinnedRunId
    set({ history: { ...get().history, [runId]: snapshot } })
    if (pinned && pinned !== runId) return
    if (!cur || cur.runId === runId || !cur.observations.length) {
      set({ currentRun: { runId, ...snapshot, liveOnly: false } })
    }
  },
  setPinned: (id) => set({ pinnedRunId: id }),
  setWidth: (w) => set({ width: Math.min(900, Math.max(360, w)) }),
  toggleCollapsed: () => set((s) => ({ collapsed: !s.collapsed })),
  toggleFullscreen: () => set((s) => ({ fullscreen: !s.fullscreen })),
  setTab: (tab) => set({ tab }),
}))
