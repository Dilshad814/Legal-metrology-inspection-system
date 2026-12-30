import React, { createContext, useContext, useEffect, useState } from "react";
import apiClient from "../api/client";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => {
    try {
      const saved = localStorage.getItem("lm_user");
      return saved ? JSON.parse(saved) : null;
    } catch {
      return null;
    }
  });
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const token = localStorage.getItem("lm_token");
    if (!token) {
      setLoading(false);
      return;
    }
    apiClient
      .get("/api/auth/me")
      .then((res) => {
        setUser(res.data);
        localStorage.setItem("lm_user", JSON.stringify(res.data));
      })
      .catch(() => {
        localStorage.removeItem("lm_token");
        localStorage.removeItem("lm_user");
        setUser(null);
      })
      .finally(() => setLoading(false));
  }, []);

  const login = async (username, password) => {
    const res = await apiClient.post("/api/auth/login", { username, password });
    const { access_token, user: userData } = res.data;
    localStorage.setItem("lm_token", access_token);
    localStorage.setItem("lm_user", JSON.stringify(userData));
    setUser(userData);
    return userData;
  };

  const logout = () => {
    localStorage.removeItem("lm_token");
    localStorage.removeItem("lm_user");
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ user, loading, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  return useContext(AuthContext);
}
