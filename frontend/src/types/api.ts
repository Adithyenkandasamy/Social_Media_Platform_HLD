/**
 * TypeScript interfaces matching the FastAPI `/api/v1` OpenAPI schemas.
 */

// ---------------------------------------------------------------------------
// Common & Pagination
// ---------------------------------------------------------------------------

export interface MessageResponse {
  message: string;
}

export interface CursorPage<T> {
  items: T[];
  next_cursor: string | null;
  has_more: boolean;
}

export interface ApiValidationErrorDetail {
  loc: Array<string | number>;
  msg: string;
  type: string;
}

export interface ApiErrorBody {
  code: string;
  message: string;
  request_id?: string | null;
  details?: ApiValidationErrorDetail[] | Record<string, unknown> | null;
}

export interface ApiErrorResponse {
  error: ApiErrorBody;
}

// ---------------------------------------------------------------------------
// Auth (`/api/v1/auth`)
// ---------------------------------------------------------------------------

export interface RegisterRequest {
  email: string;
  username: string;
  password: string;
}

export interface UserPublic {
  id: string;
  email: string;
  username: string;
  is_verified: boolean;
  is_active: boolean;
  created_at: string;
}

export interface RegisterResponse {
  user: UserPublic;
  message: string;
}

export interface VerifyEmailRequest {
  token: string;
}

export interface LoginRequest {
  email: string;
  password: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
}

export interface SessionInfo {
  id: string;
  family_id: string;
  created_at: string;
  expires_at: string;
  user_agent: string | null;
  ip_address: string | null;
}

export interface SessionListResponse {
  sessions: SessionInfo[];
}

export interface ForgotPasswordRequest {
  email: string;
}

export interface ResetPasswordRequest {
  token: string;
  new_password: string;
}

// ---------------------------------------------------------------------------
// Profiles, Skills, Experience, Education (`/api/v1/profiles`)
// ---------------------------------------------------------------------------

export type SkillProficiency = 'BEGINNER' | 'INTERMEDIATE' | 'ADVANCED' | 'EXPERT';

export type EmploymentType =
  | 'FULL_TIME'
  | 'PART_TIME'
  | 'CONTRACT'
  | 'FREELANCE'
  | 'INTERNSHIP'
  | 'OPEN_SOURCE';

export interface SkillItemRequest {
  name: string;
  proficiency: SkillProficiency;
}

export interface SkillsReplaceRequest {
  skills: SkillItemRequest[];
}

export interface SkillResponse {
  id: string;
  name: string;
  normalized_name: string;
  proficiency: SkillProficiency;
}

export interface SkillsListResponse {
  skills: SkillResponse[];
}

export interface ExperienceCreateRequest {
  company: string;
  role: string;
  description?: string | null;
  employment_type: EmploymentType;
  start_date: string;
  end_date?: string | null;
  is_current?: boolean;
}

export type ExperienceUpdateRequest = ExperienceCreateRequest;

export interface ExperienceResponse {
  id: string;
  company: string;
  role: string;
  description: string | null;
  employment_type: EmploymentType;
  start_date: string;
  end_date: string | null;
  is_current: boolean;
  created_at: string;
  updated_at: string;
}

export interface ExperienceListResponse {
  experiences: ExperienceResponse[];
}

export interface EducationCreateRequest {
  institution: string;
  degree: string;
  field_of_study?: string | null;
  start_date: string;
  end_date?: string | null;
}

export type EducationUpdateRequest = EducationCreateRequest;

export interface EducationResponse {
  id: string;
  institution: string;
  degree: string;
  field_of_study: string | null;
  start_date: string;
  end_date: string | null;
  created_at: string;
  updated_at: string;
}

export interface EducationListResponse {
  educations: EducationResponse[];
}

export interface ProfileUpdateRequest {
  full_name?: string | null;
  headline?: string | null;
  bio?: string | null;
  avatar_url?: string | null;
  location?: string | null;
  github_url?: string | null;
  linkedin_url?: string | null;
  portfolio_url?: string | null;
  website_url?: string | null;
}

export interface ProfileCompletionResponse {
  percentage: number;
  completed_fields: string[];
  missing_fields: string[];
}

export interface PublicProfileResponse {
  username: string;
  full_name: string | null;
  headline: string | null;
  bio: string | null;
  avatar_url: string | null;
  location: string | null;
  github_url: string | null;
  linkedin_url: string | null;
  portfolio_url: string | null;
  website_url: string | null;
  skills: SkillResponse[];
  experiences: ExperienceResponse[];
  educations: EducationResponse[];
}

export interface PrivateProfileResponse extends PublicProfileResponse {
  user_id: string;
  completion: ProfileCompletionResponse;
}

// ---------------------------------------------------------------------------
// Posts, Media & Project Showcases (`/api/v1/posts`, `/api/v1/feed`)
// ---------------------------------------------------------------------------

export type PostType = 'TEXT' | 'MEDIA' | 'PROJECT';
export type PostStatus = 'DRAFT' | 'PUBLISHED';
export type MediaType = 'IMAGE';

export interface ProjectDetailsInput {
  title: string;
  description: string;
  github_url?: string | null;
  live_demo_url?: string | null;
  thumbnail_url?: string | null;
  technologies?: string[];
}

export interface PostCreateRequest {
  post_type: PostType;
  content?: string | null;
  status?: PostStatus;
  project_details?: ProjectDetailsInput | null;
}

export interface ProjectPostCreateRequest {
  content?: string | null;
  status?: PostStatus;
  project_details: ProjectDetailsInput;
}

export interface PostUpdateRequest {
  content?: string | null;
  status?: PostStatus | null;
  project_details?: ProjectDetailsInput | null;
}

export interface PostAuthorPublic {
  id: string;
  username: string;
  full_name: string | null;
  avatar_url: string | null;
}

export interface PostMediaResponse {
  id: string;
  url: string;
  media_type: MediaType;
  mime_type: string;
  file_size: number;
  width: number;
  height: number;
  position: number;
  alt_text: string | null;
  created_at: string;
}

export interface ProjectTechnologyResponse {
  id: string;
  name: string;
  normalized_name: string;
}

export interface ProjectDetailsResponse {
  id: string;
  title: string;
  description: string;
  github_url: string | null;
  live_demo_url: string | null;
  thumbnail_url: string | null;
  technologies: ProjectTechnologyResponse[];
}

export interface PostResponse {
  id: string;
  post_type: PostType;
  content: string | null;
  status: PostStatus;
  created_at: string;
  updated_at: string;
  author: PostAuthorPublic;
  media: PostMediaResponse[];
  project_details: ProjectDetailsResponse | null;
  like_count: number;
  comment_count: number;
  is_liked: boolean;
}

export type PostListResponse = CursorPage<PostResponse>;

// ---------------------------------------------------------------------------
// Social: Follows, Requests & Blocks (`/api/v1/social`, `/api/v1/users`)
// ---------------------------------------------------------------------------

export type FollowStatus = 'PENDING' | 'ACCEPTED';

export interface SocialUserSummary {
  id: string;
  username: string;
  full_name: string | null;
  headline: string | null;
  avatar_url: string | null;
}

export interface FollowResponse {
  id: string;
  follower_id: string;
  followed_id: string;
  status: FollowStatus;
  created_at: string;
  accepted_at: string | null;
}

export interface FollowRequestItem {
  id: string;
  follower: SocialUserSummary;
  created_at: string;
}

export type FollowRequestListResponse = CursorPage<FollowRequestItem>;
export type SocialUserListResponse = CursorPage<SocialUserSummary>;

export interface FollowStatusResponse {
  is_following: boolean;
  is_followed_by: boolean;
  is_following_request_pending: boolean;
  is_followed_by_request_pending: boolean;
  is_blocked: boolean;
  has_blocked: boolean;
}

export interface BlockResponse {
  id: string;
  blocker_id: string;
  blocked_id: string;
  created_at: string;
}

export type BlockedUsersListResponse = CursorPage<SocialUserSummary>;

// ---------------------------------------------------------------------------
// Interactions: Likes & Comments (`/api/v1/posts/{post_id}/...`)
// ---------------------------------------------------------------------------

export interface LikeStatusResponse {
  post_id: string;
  liked: boolean;
  like_count: number;
}

export type PostLikesListResponse = CursorPage<SocialUserSummary>;

export interface CommentCreateRequest {
  content: string;
  parent_id?: string | null;
}

export interface CommentUpdateRequest {
  content: string;
}

export interface CommentAuthorPublic {
  id: string;
  username: string;
  full_name: string | null;
  avatar_url: string | null;
}

export interface CommentReplyResponse {
  id: string;
  post_id: string;
  parent_id: string;
  content: string;
  author: CommentAuthorPublic;
  created_at: string;
  updated_at: string;
}

export interface CommentResponse {
  id: string;
  post_id: string;
  parent_id: string | null;
  content: string;
  is_deleted: boolean;
  author: CommentAuthorPublic | null;
  replies: CommentReplyResponse[];
  created_at: string;
  updated_at: string;
}

export type CommentListResponse = CursorPage<CommentResponse>;

// ---------------------------------------------------------------------------
// Search & Explore (`/api/v1/search`, `/api/v1/explore`)
// ---------------------------------------------------------------------------

export type SearchType = 'ALL' | 'DEVELOPERS' | 'POSTS' | 'PROJECTS' | 'TECHNOLOGIES';

export type DeveloperSearchListResponse = CursorPage<SocialUserSummary>;

export interface TechnologySearchItem {
  id: string;
  name: string;
  normalized_name: string;
  developer_count: number;
  project_count: number;
}

export type TechnologySearchListResponse = CursorPage<TechnologySearchItem>;

export interface ProjectSuggestionItem {
  id: string;
  title: string;
  author_username: string;
}

export interface SearchSuggestionsResponse {
  developers: SocialUserSummary[];
  technologies: TechnologySearchItem[];
  projects: ProjectSuggestionItem[];
}

export interface SearchHistoryCreateRequest {
  query: string;
  search_type?: SearchType;
}

export interface SearchHistoryItem {
  id: string;
  query: string;
  search_type: SearchType;
  created_at: string;
}

export type SearchHistoryListResponse = CursorPage<SearchHistoryItem>;

// ---------------------------------------------------------------------------
// Notifications (`/api/v1/notifications`)
// ---------------------------------------------------------------------------

export type NotificationType =
  | 'FOLLOW'
  | 'FOLLOW_REQUEST'
  | 'FOLLOW_ACCEPTED'
  | 'POST_LIKE'
  | 'POST_COMMENT'
  | 'COMMENT_REPLY'
  | 'MENTION';

export interface NotificationActorSummary {
  id: string;
  username: string;
  full_name: string | null;
  avatar_url: string | null;
}

export interface NotificationResponse {
  notification_id: string;
  notification_type: NotificationType;
  actor: NotificationActorSummary | null;
  entity_type: string | null;
  entity_id: string | null;
  message: string | null;
  is_read: boolean;
  read_at: string | null;
  created_at: string;
}

export type NotificationListResponse = CursorPage<NotificationResponse>;

export interface UnreadCountResponse {
  unread_count: number;
}
