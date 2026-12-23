export type PermissionLevel = 'VIEWER' | 'DOWNLOADER' | 'EDITOR' | 'OWNER';

export interface Role {
  id: string;
  name: string;
  description: string;
}

export interface User {
  id: string;
  full_name: string;
  email: string;
  is_active: boolean;
  is_verified: boolean;
  storage_quota_bytes: number;
  storage_used_bytes: number;
  role: Role;
  created_at: string;
  updated_at: string;
}

export interface UserSearchItem {
  id: string;
  full_name: string;
  email: string;
  role_name: string;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: User;
}

export interface Folder {
  id: string;
  name: string;
  owner_id: string;
  parent_folder_id: string | null;
  created_at: string;
  file_count: number;
}

export interface EncryptionSummary {
  algorithm: string;
  key_version: string;
  format_version: string;
  total_chunks: number;
  plaintext_sha256: string;
  created_at: string;
}

export interface FileVersion {
  id: string;
  version_number: number;
  file_size: number;
  content_type: string;
  uploaded_by: string | null;
  created_at: string;
}

export interface FilePermissionItem {
  id: string;
  file_id: string;
  user_id: string;
  user_name: string;
  user_email: string;
  permission_level: PermissionLevel;
  granted_by: string | null;
  created_at: string;
  updated_at: string;
}

export interface FileItem {
  id: string;
  owner_id: string;
  owner_name: string | null;
  owner_email: string | null;
  folder_id: string | null;
  folder_name: string | null;
  original_filename: string;
  content_type: string;
  file_size: number;
  category: string;
  storage_provider: string;
  status: string;
  current_version: number;
  effective_permission: PermissionLevel;
  encryption: EncryptionSummary | null;
  created_at: string;
  updated_at: string;
}

export interface FileDetail extends FileItem {
  versions: FileVersion[];
  permissions: FilePermissionItem[];
}

export interface PaginatedMeta {
  page: number;
  page_size: number;
  total: number;
  total_pages: number;
}

export interface PaginatedResponse<T> {
  items: T[];
  meta: PaginatedMeta;
}

export interface AuditEvent {
  action: string;
  actor_id?: string;
  actor_email?: string;
  resource_type?: string;
  resource_id?: string;
  outcome: string;
  details?: Record<string, unknown>;
  timestamp: string;
}

export interface DashboardMetrics {
  total_files: number;
  total_folders: number;
  storage_used_bytes: number;
  storage_quota_bytes: number;
  available_quota_bytes: number;
  shared_by_me_count: number;
  shared_with_me_count: number;
  encrypted_files_count: number;
  recent_files: FileItem[];
  recent_activity: AuditEvent[];
}

export interface ShareItem {
  id: string;
  file_id: string;
  file_name: string;
  file_size: number;
  file_content_type: string;
  file_category: string;
  creator_id: string;
  creator_name: string;
  creator_email: string;
  recipient_id: string | null;
  recipient_name: string | null;
  recipient_email: string | null;
  is_link_share: boolean;
  permission_level: PermissionLevel;
  expires_at: string | null;
  max_downloads: number | null;
  download_count: number;
  is_revoked: boolean;
  revoked_at: string | null;
  created_at: string;
}

export interface ShareCreatedResponse extends ShareItem {
  share_token: string | null;
}

export interface ShareListResponse {
  shared_by_me: ShareItem[];
  shared_with_me: ShareItem[];
}

export interface ShareAccessInfo {
  share_id: string;
  file_id: string;
  file_name: string;
  file_size: number;
  content_type: string;
  category: string;
  creator_name: string;
  permission_level: PermissionLevel;
  expires_at: string | null;
  max_downloads: number | null;
  download_count: number;
  remaining_downloads: number | null;
  can_download: boolean;
}

export interface AuditLogItem {
  event_id: string;
  action: string;
  actor_id: string | null;
  actor_email: string | null;
  resource_type: string | null;
  resource_id: string | null;
  outcome: string;
  ip_address: string | null;
  user_agent: string | null;
  details: Record<string, unknown>;
  timestamp: string;
}

export interface NotificationItem {
  id: string;
  user_id: string;
  category: string;
  title: string;
  message: string;
  resource_type: string | null;
  resource_id: string | null;
  is_read: boolean;
  read_at: string | null;
  created_at: string;
}

export interface SecurityAlertItem {
  id: string;
  rule_code: string;
  title: string;
  description: string;
  severity: 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL' | string;
  status: 'OPEN' | 'ACKNOWLEDGED' | 'RESOLVED' | 'DISMISSED' | string;
  user_id: string | null;
  user_email: string | null;
  resource_type: string | null;
  resource_id: string | null;
  source_ip: string | null;
  trigger_count: number;
  acknowledged_by: string | null;
  acknowledged_at: string | null;
  resolved_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface UserAnalytics {
  total_files: number;
  storage_used_bytes: number;
  storage_quota_bytes: number;
  shared_by_me_count: number;
  shared_with_me_count: number;
  active_share_links_count: number;
  expiring_share_links_count: number;
  unread_notifications_count: number;
  recent_downloads: AuditLogItem[];
  recent_activity: AuditLogItem[];
  recent_notifications: Array<{
    id: string;
    category: string;
    title: string;
    message: string;
    is_read: boolean;
    created_at: string;
  }>;
}

export interface FileAnalytics {
  total_files: number;
  total_encrypted_storage_bytes: number;
  total_shares: number;
  active_shares: number;
  file_type_distribution: Array<{category: string; count: number; size_bytes: number}>;
  activity_timeline: Array<{date: string; uploads: number; downloads: number; previews: number}>;
  most_accessed_files: Array<{file_id: string; count: number}>;
}

export interface SecurityAnalytics {
  successful_logins: number;
  failed_logins: number;
  unauthorized_access_attempts: number;
  open_security_alerts: number;
  total_security_alerts: number;
  revoked_sharing_permissions: number;
  expired_sharing_links: number;
  login_timeline: Array<{
    date: string;
    successful_logins: number;
    failed_logins: number;
    unauthorized_attempts: number;
    alerts: number;
  }>;
  recent_security_events: AuditLogItem[];
}

export interface AdminAnalytics {
  total_users: number;
  active_users: number;
  suspended_users: number;
  total_files: number;
  total_storage_bytes: number;
  total_shares: number;
  active_shares: number;
  open_security_alerts: number;
  total_notifications: number;
  recent_admin_activities: AuditLogItem[];
  system_health: {
    relational_db: string;
    audit_mongodb: {status: string; mode: string};
    cache_redis: {status: string; mode: string};
    storage_provider: string;
    smtp_enabled: boolean;
  };
}

export interface StorageAnalytics {
  total_quota_bytes: number;
  total_used_bytes: number;
  available_bytes: number;
  utilization_percent: number;
  storage_by_category: Array<{category: string; size_bytes: number}>;
  top_users: Array<{name: string; email: string; quota_bytes: number; used_bytes: number}>;
}
