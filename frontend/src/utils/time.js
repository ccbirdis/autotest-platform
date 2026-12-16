export const nowIso = () => new Date().toISOString()

export const fmt = (iso) =>
  iso ? new Date(iso).toLocaleString('zh-CN', { hour12: false }) : '-'

export const fmtTime = (iso) =>
  iso ? new Date(iso).toLocaleTimeString('zh-CN', { hour12: false }) : ''

export const fmtMonthDay = (iso) => {
  if (!iso) return '--'
  const d = new Date(iso)
  return `${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

export const dayKey = (iso) => {
  const d = new Date(iso)
  return `${d.getFullYear()}-${d.getMonth() + 1}-${d.getDate()}`
}
