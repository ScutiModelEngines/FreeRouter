import { ref } from 'vue'
import type { AnalysisRange } from '../api/api'

/** Kept while the app is open, so every Analysis page shows the same time. */
export const range = ref<AnalysisRange>('7d')

export const RANGES: { value: AnalysisRange; label: string }[] = [
  { value: '24h', label: 'Last 24 hours' }, { value: '7d', label: 'Last 7 days' }, { value: '30d', label: 'Last 30 days' }, { value: 'all', label: 'All time' },
]
