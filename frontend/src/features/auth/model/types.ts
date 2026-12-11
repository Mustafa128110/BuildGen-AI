export interface User {
  id: string;
  name: string;
  email: string;
  username: string | null;
  role: string;
  organization: string;
  avatar: string;
  quotaUsed: number;
  quotaTotal: number;
}

export interface AuthResult {
  success: boolean;
  error?: string;
  message?: string;
  field?: AuthField;
  user?: User;
}

export type AuthField = "username" | "email" | "identifier" | "fullName" | "organization" | "password" | "confirmPassword" | "remember";
