
import type { AuthResult,User } from "../model/types";
import React,{ createContext,useCallback,useContext,useEffect,useRef,useState } from "react";
import { authRequest } from "./request";

export type { User } from "../model/types";
export interface RegistrationInput { username: string; email: string; password: string; confirmPassword: string; fullName: string; organization: string }
interface AuthContextType {
  user: User | null;
  loading: boolean;
  loginWithCredentials: (identifier: string, password: string, remember?: boolean) => Promise<AuthResult>;
  register: (input: RegistrationInput) => Promise<AuthResult>;
  logout: () => Promise<AuthResult>;
}

const AuthContext = createContext<AuthContextType | null>(null);


export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const sequence = useRef({ version: 0 });

  const refreshSession = useCallback(async () => {
    const request = ++sequence.current.version;
    const result = await authRequest("session");
    if (request !== sequence.current.version) return;
    setUser(result.success && result.user ? result.user : null);
    setLoading(false);
  }, []);

  useEffect(() => {
    const requestState = sequence.current;
    // Remove the previous version's password-bearing, unverified identity cache.
    try { localStorage.removeItem("buildgen_auth_user"); } catch { /* Storage may be disabled. */ }
    void refreshSession();
    const onFocus = () => { void refreshSession(); };
    const onVisibility = () => { if (document.visibilityState === "visible") void refreshSession(); };
    const onPageShow = (event: PageTransitionEvent) => { if (event.persisted) void refreshSession(); };
    const channel = typeof BroadcastChannel !== "undefined" ? new BroadcastChannel("buildgen-auth") : null;
    if (channel) channel.onmessage = () => { void refreshSession(); };
    window.addEventListener("focus", onFocus);
    window.addEventListener("pageshow", onPageShow);
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      ++requestState.version;
      channel?.close();
      window.removeEventListener("focus", onFocus);
      window.removeEventListener("pageshow", onPageShow);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [refreshSession]);

  const loginWithCredentials = async (identifier: string, password: string, remember = false) => {
    const request = ++sequence.current.version; setLoading(true); setUser(null);
    const result = await authRequest("login", { identifier, password, remember });
    if (request === sequence.current.version) {
      setUser(result.success && result.user ? result.user : null);
      setLoading(false);
    }
    return result;
  };

  const register = async (input: RegistrationInput) => {
    ++sequence.current.version; setLoading(true);
    const result = await authRequest("register", input);
    if (result.success) setUser(null);
    setLoading(false); return result;
  };

  const logout = async () => {
    ++sequence.current.version; setLoading(true);
    const result = await authRequest("logout", {});
    setLoading(false);
    if (result.success) {
      setUser(null);
      const channel = typeof BroadcastChannel !== "undefined" ? new BroadcastChannel("buildgen-auth") : null;
      channel?.postMessage("signed-out"); channel?.close();
      // Full navigation discards previously cached member route trees.
      window.location.replace("/sign-in");
    }
    return result;
  };

  return <AuthContext.Provider value={{ user, loading, loginWithCredentials, register, logout }}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside AuthProvider");
  return context;
}
