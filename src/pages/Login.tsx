import { useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useToast } from "@/hooks/use-toast";
import { useAuth, type User } from "@/contexts/AuthContext";
import { apiEndpoints } from "@/lib/api";
import type { DemoAccount, DemoAccountsResponse } from "@/lib/demoUsers";
import { SignInCard } from "@/components/ui/sign-in-card-2";

export default function Login() {
  const navigate = useNavigate();
  const { toast } = useToast();
  const { login, isAuthenticated, isLoading } = useAuth();
  const [showPassword, setShowPassword] = useState(false);
  const [rememberMe, setRememberMe] = useState(false);
  const [activeDemoRole, setActiveDemoRole] = useState<string | null>(null);
  const [formData, setFormData] = useState({ email: "", password: "" });

  useEffect(() => {
    if (!isLoading && isAuthenticated) {
      navigate("/", { replace: true });
    }
  }, [isAuthenticated, isLoading, navigate]);

  const demoAccountsQuery = useQuery<DemoAccountsResponse>({
    queryKey: ["auth-demo-accounts"],
    queryFn: async () => apiEndpoints.auth.demoAccounts(),
    retry: false,
    staleTime: 5 * 60 * 1000,
  });

  const handleAuthSuccess = (data: { access_token: string; user: User }) => {
    login(data.access_token, data.user, rememberMe);
    toast({
      title: "Login successful",
      description: `Welcome back, ${data.user.first_name}!`,
    });
    navigate("/");
  };

  const handleAuthError = (error: Error) => {
    toast({
      title: "Login failed",
      description: error.message || "Invalid email or password",
      variant: "destructive",
    });
    setActiveDemoRole(null);
  };

  const loginMutation = useMutation({
    mutationFn: async (data: { email: string; password: string; remember_me?: boolean }) => {
      return apiEndpoints.auth.login(data);
    },
    onSuccess: handleAuthSuccess,
    onError: handleAuthError,
  });

  const demoLoginMutation = useMutation({
    mutationFn: async (data: { role: string; employee_id?: number; remember_me?: boolean }) => {
      return apiEndpoints.auth.demoLogin(data);
    },
    onSuccess: handleAuthSuccess,
    onError: handleAuthError,
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!formData.email || !formData.password) {
      toast({
        title: "Validation error",
        description: "Please fill in all fields",
        variant: "destructive",
      });
      return;
    }
    setActiveDemoRole(null);
    loginMutation.mutate({ email: formData.email, password: formData.password, remember_me: rememberMe });
  };

  const handleDemoLogin = (account: DemoAccount) => {
    setActiveDemoRole(account.role);
    demoLoginMutation.mutate({
      role: account.role,
      employee_id: account.id,
      remember_me: rememberMe,
    });
  };

  const demoAccounts = demoAccountsQuery.data?.enabled ? demoAccountsQuery.data.accounts ?? [] : [];
  const isSubmitting = loginMutation.isPending || demoLoginMutation.isPending;

  return (
    <SignInCard
      email={formData.email}
      password={formData.password}
      onEmailChange={(email) => setFormData((prev) => ({ ...prev, email }))}
      onPasswordChange={(password) => setFormData((prev) => ({ ...prev, password }))}
      showPassword={showPassword}
      onTogglePassword={() => setShowPassword((v) => !v)}
      rememberMe={rememberMe}
      onRememberMeChange={setRememberMe}
      isLoading={isSubmitting}
      onSubmit={handleSubmit}
      demoAccounts={demoAccounts}
      onDemoLogin={handleDemoLogin}
      activeDemoRole={activeDemoRole}
    />
  );
}
