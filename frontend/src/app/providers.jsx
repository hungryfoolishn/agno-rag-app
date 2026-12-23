import React from 'react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { ConfigProvider, App as AntdApp } from 'antd'
import zhCN from 'antd/locale/zh_CN'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { retry: 1, refetchOnWindowFocus: false, staleTime: 30000 },
    mutations: { retry: 0 },
  },
})

if (typeof window !== 'undefined') window.__qc = queryClient

export default function Providers({ children }) {
  return (
    <QueryClientProvider client={queryClient}>
      <ConfigProvider
        locale={zhCN}
        theme={{
          token: {
            colorPrimary: '#2563EB',
            colorPrimaryHover: '#1D4ED8',
            colorBgLayout: '#F7F8FA',
            colorText: '#1F2937',
            colorTextSecondary: '#64748B',
            colorBorder: '#E5E7EB',
            colorSuccess: '#16A34A',
            colorWarning: '#D97706',
            colorError: '#DC2626',
            borderRadius: 8,
            fontSize: 14,
          },
        }}
      >
        <AntdApp>{children}</AntdApp>
      </ConfigProvider>
    </QueryClientProvider>
  )
}
