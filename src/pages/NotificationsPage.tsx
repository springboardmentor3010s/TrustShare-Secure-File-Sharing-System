import {useCallback, useEffect, useState} from 'react';
import {Bell, CheckCheck, RefreshCw} from 'lucide-react';
import {AppLayout} from '../components/AppLayout';
import {useToast} from '../context/ToastContext';
import {apiClient} from '../services/apiClient';
import {NotificationItem, PaginatedResponse} from '../types/api';
import {formatDateTime} from '../utils/format';

const CATEGORIES = ['ALL', 'SHARE', 'FILE', 'SECURITY', 'ADMIN'];

export function NotificationsPage() {
  const {showToast} = useToast();
  const [items, setItems] = useState<NotificationItem[]>([]);
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [category, setCategory] = useState('ALL');
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [loading, setLoading] = useState(true);

  const loadNotifications = useCallback(async () => {
    setLoading(true);
    try {
      const res = await apiClient.get<PaginatedResponse<NotificationItem>>('/notifications/', {
        params: {
          unread_only: unreadOnly,
          category: category === 'ALL' ? undefined : category,
          page,
          page_size: 20,
        },
      });
      setItems(res.data.items);
      setTotalPages(res.data.meta.total_pages);
    } catch {
      showToast('Failed to load notifications.', 'error');
    } finally {
      setLoading(false);
    }
  }, [unreadOnly, category, page, showToast]);

  useEffect(() => {
    void loadNotifications();
  }, [loadNotifications]);

  const markRead = async (id: string) => {
    try {
      await apiClient.patch(`/notifications/${id}/read`);
      setItems((prev) => prev.map((n) => (n.id === id ? {...n, is_read: true} : n)));
    } catch {
      showToast('Could not mark notification as read.', 'error');
    }
  };

  const markAllRead = async () => {
    try {
      await apiClient.patch('/notifications/read-all');
      setItems((prev) => prev.map((n) => ({...n, is_read: true})));
      showToast('All notifications marked as read.', 'success');
    } catch {
      showToast('Could not update notifications.', 'error');
    }
  };

  return (
    <AppLayout title="Notifications" breadcrumb="Inbox">
      <div className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3 bg-white border border-slate-200 rounded-md p-4">
          <div className="flex flex-wrap items-center gap-2">
            {CATEGORIES.map((cat) => (
              <button
                key={cat}
                type="button"
                onClick={() => {
                  setCategory(cat);
                  setPage(1);
                }}
                className={`px-3 py-1.5 text-xs font-medium rounded-md border transition-colors cursor-pointer ${
                  category === cat
                    ? 'bg-slate-900 text-white border-slate-900'
                    : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50'
                }`}
              >
                {cat === 'ALL' ? 'All Categories' : cat}
              </button>
            ))}
            <label className="ml-2 inline-flex items-center gap-2 text-xs text-slate-700 cursor-pointer">
              <input
                type="checkbox"
                checked={unreadOnly}
                onChange={(e) => {
                  setUnreadOnly(e.target.checked);
                  setPage(1);
                }}
                className="rounded border-slate-300 text-slate-900 focus:ring-slate-900"
              />
              Unread only
            </label>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => void markAllRead()}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-slate-700 bg-white border border-slate-200 rounded-md hover:bg-slate-50 cursor-pointer"
            >
              <CheckCheck className="h-3.5 w-3.5" />
              Mark all read
            </button>
            <button
              type="button"
              onClick={() => void loadNotifications()}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-slate-700 bg-white border border-slate-200 rounded-md hover:bg-slate-50 cursor-pointer"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh
            </button>
          </div>
        </div>

        <div className="bg-white border border-slate-200 rounded-md divide-y divide-slate-100">
          {loading ? (
            <div className="p-8 text-center text-xs text-slate-500">Loading notifications…</div>
          ) : items.length === 0 ? (
            <div className="p-12 text-center space-y-2">
              <Bell className="h-7 w-7 text-slate-300 mx-auto" />
              <p className="text-sm font-medium text-slate-900">No notifications found</p>
              <p className="text-xs text-slate-500">
                File shares, permission updates, security alerts, and account events appear here.
              </p>
            </div>
          ) : (
            items.map((notif) => (
              <div
                key={notif.id}
                className={`p-4 sm:px-5 flex flex-col sm:flex-row sm:items-center justify-between gap-3 ${
                  notif.is_read ? 'bg-white' : 'bg-blue-50/40'
                }`}
              >
                <div className="min-w-0 space-y-1">
                  <div className="flex flex-wrap items-center gap-2 text-xs">
                    <span className="font-mono font-semibold text-slate-600">{notif.category}</span>
                    <span className="text-slate-300">·</span>
                    <span className="text-slate-500 font-mono tabular-nums">
                      {formatDateTime(notif.created_at)}
                    </span>
                    {!notif.is_read && (
                      <span className="text-blue-700 font-semibold">Unread</span>
                    )}
                  </div>
                  <p className="text-sm font-semibold text-slate-900">{notif.title}</p>
                  <p className="text-xs text-slate-600 leading-relaxed">{notif.message}</p>
                </div>

                {!notif.is_read && (
                  <button
                    type="button"
                    onClick={() => void markRead(notif.id)}
                    className="self-start sm:self-center shrink-0 px-3 py-1.5 text-xs font-medium text-slate-700 bg-white border border-slate-200 rounded-md hover:bg-slate-50 cursor-pointer"
                  >
                    Mark read
                  </button>
                )}
              </div>
            ))
          )}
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
