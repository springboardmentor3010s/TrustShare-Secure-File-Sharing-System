import {useCallback, useEffect, useState} from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {RefreshCw} from 'lucide-react';
import {AppLayout} from '../components/AppLayout';
import {apiClient} from '../services/apiClient';
import {FileAnalytics, StorageAnalytics} from '../types/api';
import {formatBytes} from '../utils/format';

const CHART_COLORS = ['#0f172a', '#1d4ed8', '#0f766e', '#64748b', '#b45309', '#475569'];

export function AnalyticsPage() {
  const [days, setDays] = useState(14);
  const [fileAnalytics, setFileAnalytics] = useState<FileAnalytics | null>(null);
  const [storageAnalytics, setStorageAnalytics] = useState<StorageAnalytics | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAnalytics = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [filesRes, storageRes] = await Promise.all([
        apiClient.get<FileAnalytics>('/analytics/files', {params: {days}}),
        apiClient.get<StorageAnalytics>('/analytics/storage'),
      ]);
      setFileAnalytics(filesRes.data);
      setStorageAnalytics(storageRes.data);
    } catch {
      setError('Unable to load analytics right now.');
    } finally {
      setLoading(false);
    }
  }, [days]);

  useEffect(() => {
    void loadAnalytics();
  }, [loadAnalytics]);

  const timelineData = (fileAnalytics?.activity_timeline ?? []).map((row) => ({
    ...row,
    label: row.date.slice(5),
  }));

  const typeDist = fileAnalytics?.file_type_distribution ?? [];
  const storageByCategory = storageAnalytics?.storage_by_category ?? [];

  return (
    <AppLayout title="Analytics" breadcrumb="Insights">
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="text-sm text-slate-600">
              Live metrics computed directly from encrypted file records and audit events.
            </p>
          </div>
          <div className="flex items-center gap-2">
            {[7, 14, 30].map((range) => (
              <button
                key={range}
                type="button"
                onClick={() => setDays(range)}
                className={`px-3 py-1.5 text-xs font-medium rounded-md border transition-colors cursor-pointer ${
                  days === range
                    ? 'bg-slate-900 text-white border-slate-900'
                    : 'bg-white text-slate-700 border-slate-200 hover:bg-slate-50'
                }`}
              >
                {range}d
              </button>
            ))}
            <button
              type="button"
              onClick={() => void loadAnalytics()}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-slate-700 bg-white border border-slate-200 rounded-md hover:bg-slate-50 cursor-pointer"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh
            </button>
          </div>
        </div>

        {error && (
          <div className="rounded-md border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700">
            {error}
          </div>
        )}

        {loading && !fileAnalytics ? (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            {[1, 2, 3, 4].map((i) => (
              <div key={i} className="h-24 rounded-md border border-slate-200 bg-white animate-pulse" />
            ))}
          </div>
        ) : (
          <>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
              <div className="bg-white border border-slate-200 rounded-md p-5">
                <p className="text-xs font-medium text-slate-500">Encrypted Files</p>
                <p className="mt-2 text-2xl font-bold text-slate-900 font-mono tabular-nums">
                  {fileAnalytics?.total_files ?? 0}
                </p>
              </div>
              <div className="bg-white border border-slate-200 rounded-md p-5">
                <p className="text-xs font-medium text-slate-500">Encrypted Storage Used</p>
                <p className="mt-2 text-2xl font-bold text-slate-900 font-mono tabular-nums">
                  {formatBytes(fileAnalytics?.total_encrypted_storage_bytes ?? 0)}
                </p>
              </div>
              <div className="bg-white border border-slate-200 rounded-md p-5">
                <p className="text-xs font-medium text-slate-500">Active Shares</p>
                <p className="mt-2 text-2xl font-bold text-slate-900 font-mono tabular-nums">
                  {fileAnalytics?.active_shares ?? 0}
                </p>
                <p className="mt-1 text-xs text-slate-500 font-mono tabular-nums">
                  of {fileAnalytics?.total_shares ?? 0} total
                </p>
              </div>
              <div className="bg-white border border-slate-200 rounded-md p-5">
                <p className="text-xs font-medium text-slate-500">Quota Utilization</p>
                <p className="mt-2 text-2xl font-bold text-slate-900 font-mono tabular-nums">
                  {storageAnalytics?.utilization_percent ?? 0}%
                </p>
                <p className="mt-1 text-xs text-slate-500 font-mono tabular-nums">
                  {formatBytes(storageAnalytics?.available_bytes ?? 0)} free
                </p>
              </div>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
              <div className="lg:col-span-2 bg-white border border-slate-200 rounded-md p-5">
                <h2 className="text-sm font-semibold text-slate-900 mb-1">
                  File Activity Trend ({days} Days)
                </h2>
                <p className="text-xs text-slate-500 mb-4">
                  Uploads, inline previews, and authenticated downloads recorded in audit logs.
                </p>
                <div className="h-72 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={timelineData} margin={{top: 5, right: 16, left: -12, bottom: 5}}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="label" tick={{fontSize: 11, fill: '#64748b'}} />
                      <YAxis allowDecimals={false} tick={{fontSize: 11, fill: '#64748b'}} />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: '#fff',
                          borderColor: '#cbd5e1',
                          fontSize: '12px',
                        }}
                      />
                      <Legend wrapperStyle={{fontSize: '12px'}} />
                      <Line type="monotone" dataKey="uploads" stroke="#0f172a" strokeWidth={2} dot={{r: 2}} />
                      <Line type="monotone" dataKey="previews" stroke="#1d4ed8" strokeWidth={2} dot={{r: 2}} />
                      <Line type="monotone" dataKey="downloads" stroke="#0f766e" strokeWidth={2} dot={{r: 2}} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div className="bg-white border border-slate-200 rounded-md p-5">
                <h2 className="text-sm font-semibold text-slate-900 mb-1">File Type Distribution</h2>
                <p className="text-xs text-slate-500 mb-4">Count of active encrypted files by category.</p>
                {typeDist.length === 0 ? (
                  <div className="h-72 flex items-center justify-center text-xs text-slate-500">
                    Upload files to see category breakdown.
                  </div>
                ) : (
                  <div className="h-72 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <PieChart>
                        <Pie
                          data={typeDist}
                          dataKey="count"
                          nameKey="category"
                          cx="50%"
                          cy="46%"
                          innerRadius={48}
                          outerRadius={82}
                          paddingAngle={2}
                        >
                          {typeDist.map((entry, idx) => (
                            <Cell key={entry.category} fill={CHART_COLORS[idx % CHART_COLORS.length]} />
                          ))}
                        </Pie>
                        <Tooltip
                          contentStyle={{
                            backgroundColor: '#fff',
                            borderColor: '#cbd5e1',
                            fontSize: '12px',
                          }}
                        />
                        <Legend wrapperStyle={{fontSize: '11px'}} />
                      </PieChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </div>
            </div>

            <div className="bg-white border border-slate-200 rounded-md p-5">
              <h2 className="text-sm font-semibold text-slate-900 mb-1">Storage Usage by Category</h2>
              <p className="text-xs text-slate-500 mb-4">Total plaintext byte footprint stored as AES-256-GCM ciphertext.</p>
              {storageByCategory.length === 0 ? (
                <div className="h-56 flex items-center justify-center text-xs text-slate-500">
                  No storage usage recorded yet.
                </div>
              ) : (
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={storageByCategory} margin={{top: 5, right: 16, left: 0, bottom: 5}}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="category" tick={{fontSize: 11, fill: '#64748b'}} />
                      <YAxis
                        tickFormatter={(val) => formatBytes(Number(val))}
                        tick={{fontSize: 11, fill: '#64748b'}}
                      />
                      <Tooltip
                        formatter={(val) => [formatBytes(Number(val)), 'Storage']}
                        contentStyle={{
                          backgroundColor: '#fff',
                          borderColor: '#cbd5e1',
                          fontSize: '12px',
                        }}
                      />
                      <Bar dataKey="size_bytes" fill="#1d4ed8" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>
          </>
        )}
      </div>
    </AppLayout>
  );
}
