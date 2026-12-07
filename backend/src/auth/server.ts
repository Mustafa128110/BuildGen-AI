// Stable public server contract. Routes and other features depend on this facade,
// never on the provider's internal implementation or another feature's UI.
export { authConfiguration } from "./provider.ts";
export { AUTH_COOKIES, readCookies, clearSessionCookies, setSessionCookies } from "./cookies.ts";
export { isRegisteredUser, resolveSession } from "./session.ts";
export { userView } from "./profile.ts";
export { signIn, registerAccount, confirmEmail, signOut, sendOtp, verifyOtpCode } from "./service.ts";
