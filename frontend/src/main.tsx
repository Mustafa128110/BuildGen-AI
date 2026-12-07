import { createRoot } from "react-dom/client";
import { AuthProvider } from "@/context/AuthContext";
import App from "./app";
import "./styles/globals.css";
import "./styles/editorial-theme.css";

const root = document.getElementById("root");
if (!root) throw new Error("BuildGen root element is missing.");
createRoot(root).render(<AuthProvider><App /></AuthProvider>);
