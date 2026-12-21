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
