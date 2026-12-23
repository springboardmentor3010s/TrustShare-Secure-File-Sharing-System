import {useCallback, useEffect, useState} from 'react';
import {Activity, RefreshCw} from 'lucide-react';
import {AppLayout} from '../components/AppLayout';
import {useAuth} from '../context/AuthContext';
import {apiClient} from '../services/apiClient';
import {AuditLogItem, PaginatedResponse} from '../types/api';
import {formatDateTime} from '../utils/format';

export function ActivityPage() {
  const {user} = useAuth();
  const [items, setItems] = useState<AuditLogItem[]>([]);
  const [outcome, setOutcome] = useState('');
  const [actionFilter, setActionFilter] = useState('');
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [loading, setLoading] = useState(true);

  const loadHistory = useCallback(async () => {
    if (!user) return;
    setLoading(true);
    try {
      const res = await apiClient.get<PaginatedResponse<AuditLogItem>>(
        `/audit-logs/user/${user.id}`,
        {
          params: {
            outcome: outcome || undefined,
            action: actionFilter || undefined,
            page,
            page_size: 20,
          },
        }
      );
      setItems(res.data.items);
      setTotalPages(res.data.meta.total_pages);
    } finally {
      setLoading(false);
    }
  }, [user, outcome, actionFilter, page]);

  useEffect(() => {
    void loadHistory();
  }, [loadHistory]);

  return (
    <AppLayout title="Activity History" breadcrumb="Audit">
      <div className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3 bg-white border border-slate-200 rounded-md p-4">
          <div className="flex flex-wrap items-center gap-3">
            <select
              value={actionFilter}
              onChange={(e) => {
                setActionFilter(e.target.value);
                setPage(1);
              }}
              className="text-xs border border-slate-200 rounded-md px-3 py-1.5 bg-white text-slate-700"
            >
              <option value="">All Actions</option>
              <option value="FILE_UPLOADED">FILE_UPLOADED</option>
              <option value="FILE_PREVIEWED">FILE_PREVIEWED</option>
              <option value="FILE_DOWNLOADED">FILE_DOWNLOADED</option>
              <option value="FILE_DELETED">FILE_DELETED</option>
              <option value="SHARE_CREATED">SHARE_CREATED</option>
              <option value="SHARE_LINK_CREATED">SHARE_LINK_CREATED</option>
              <option value="SHARE_REVOKED">SHARE_REVOKED</option>
              <option value="USER_LOGIN">USER_LOGIN</option>
              <option value="PASSWORD_CHANGED">PASSWORD_CHANGED</option>
              <option value="ACCESS_DENIED">ACCESS_DENIED</option>
            </select>
            <select
              value={outcome}
              onChange={(e) => {
                setOutcome(e.target.value);
                setPage(1);
              }}
              className="text-xs border border-slate-200 rounded-md px-3 py-1.5 bg-white text-slate-700"
            >
              <option value="">All Outcomes</option>
              <option value="SUCCESS">SUCCESS</option>
              <option value="FAILURE">FAILURE</option>
              <option value="ALERT">ALERT</option>
            </select>
          </div>
          <button
            type="button"
            onClick={() => void loadHistory()}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-slate-700 bg-white border border-slate-200 rounded-md hover:bg-slate-50 cursor-pointer"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
        </div>

        <div className="bg-white border border-slate-200 rounded-md overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50 text-[11px] uppercase tracking-wider text-slate-500">
                  <th className="px-4 py-3 font-medium">Timestamp</th>
                  <th className="px-4 py-3 font-medium">Action</th>
                  <th className="px-4 py-3 font-medium">Resource</th>
                  <th className="px-4 py-3 font-medium">Outcome</th>
                  <th className="px-4 py-3 font-medium">IP Address</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-xs">
                {loading ? (
                  <tr>
                    <td colSpan={5} className="px-4 py-8 text-center text-slate-500">
                      Loading activity history…
                    </td>
                  </tr>
                ) : items.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="px-4 py-12 text-center text-slate-500">
                      <Activity className="h-6 w-6 text-slate-300 mx-auto mb-2" />
                      No matching activity events recorded.
                    </td>
                  </tr>
                ) : (
                  items.map((ev) => (
                    <tr key={ev.event_id} className="hover:bg-slate-50">
                      <td className="px-4 py-3 font-mono tabular-nums text-slate-600 whitespace-nowrap">
                        {formatDateTime(ev.timestamp)}
                      </td>
                      <td className="px-4 py-3 font-mono font-medium text-slate-900 whitespace-nowrap">
                        {ev.action}
                      </td>
                      <td className="px-4 py-3 text-slate-600">
                        {ev.resource_type ? `${ev.resource_type}` : '—'}
                        {ev.resource_id ? (
                          <span className="ml-1.5 font-mono text-slate-400">
                            {ev.resource_id.slice(0, 8)}
                          </span>
                        ) : null}
                      </td>
                      <td
                        className={`px-4 py-3 font-mono font-semibold whitespace-nowrap ${
                          ev.outcome === 'FAILURE'
                            ? 'text-red-700'
                            : ev.outcome === 'ALERT'
                              ? 'text-amber-700'
                              : 'text-emerald-700'
                        }`}
                      >
                        {ev.outcome}
                      </td>
                      <td className="px-4 py-3 font-mono text-slate-500 whitespace-nowrap">
                        {ev.ip_address || '—'}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>

        {totalPages > 1 && (
          <div className="flex items-center justify-between text-xs text-slate-600">
            <span className="font-mono tabular-nums">
              Page {page} of {totalPages}
            </span>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => setPage((p) => p - 1)}
                className="px-3 py-1.5 border border-slate-200 rounded-md bg-white disabled:opacity-50 cursor-pointer"
              >
                Previous
              </button>
              <button
                type="button"
                disabled={page >= totalPages}
                onClick={() => setPage((p) => p + 1)}
                className="px-3 py-1.5 border border-slate-200 rounded-md bg-white disabled:opacity-50 cursor-pointer"
              >
                Next
              </button>
            </div>
          </div>
        )}
      </div>
    </AppLayout>
  );
}
