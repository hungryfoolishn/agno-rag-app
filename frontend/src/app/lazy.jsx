import React, { lazy, Suspense } from 'react'
import { Spin } from 'antd'

export function Lazy(fn) {
  const C = lazy(fn)
  return <Suspense fallback={<Spin style={{ display: 'block', margin: '100px auto' }} />}><C /></Suspense>
}
