import { create } from 'zustand';

export interface AuthUserSummary {
  user_id?: string;
  username: string;
  full_name?: string | null;
  headline?: string | null;
  avatar_url?: string | null;
}

interface AuthState {
  accessToken: string | null;
  currentUser: AuthUserSummary | null;
  isAuthenticated: boolean;
  isBootstrapping: boolean;
  setAccessToken: (token: string | null) => void;
  setCurrentUser: (user: AuthUserSummary | null) => void;
  setSession: (token: string, user?: AuthUserSummary | null) => void;
  setBootstrapping: (bootstrapping: boolean) => void;
  clearAuth: () => void;
}

export const useAuthStore = create<AuthState>((set) => ({
  accessToken: null,
  currentUser: null,
  isAuthenticated: false,
  isBootstrapping: true,
  setAccessToken: (accessToken) =>
    set({
      accessToken,
      isAuthenticated: Boolean(accessToken),
    }),
  setCurrentUser: (currentUser) => set({ currentUser }),
  setSession: (accessToken, currentUser) =>
    set((state) => ({
      accessToken,
      currentUser: currentUser !== undefined ? currentUser : state.currentUser,
      isAuthenticated: true,
      isBootstrapping: false,
    })),
  setBootstrapping: (isBootstrapping) => set({ isBootstrapping }),
  clearAuth: () =>
    set({
      accessToken: null,
      currentUser: null,
      isAuthenticated: false,
      isBootstrapping: false,
    }),
}));
