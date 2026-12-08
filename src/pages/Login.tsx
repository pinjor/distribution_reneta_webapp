import { useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { useMutation } from "@tanstack/react-query";
import { useToast } from "@/hooks/use-toast";
import { useAuth } from "@/contexts/AuthContext";
import { apiEndpoints } from "@/lib/api";
import { SignInCard } from "@/components/ui/sign-in-card-2";

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const PHONE_PATTERN = /^\+?[\d\s-]{10,16}$/;

export default function Login() {
  const navigate = useNavigate();
  const { toast } = useToast();
  const { login, isAuthenticated, isLoading } = useAuth();
  const [showPassword, setShowPassword] = useState(false);
  const [rememberMe, setRememberMe] = useState(false);
  const [formData, setFormData] = useState({ email: "", password: "" });
  const [emailError, setEmailError] = useState<string | undefined>();
  const [passwordError, setPasswordError] = useState<string | undefined>();
  const [formError, setFormError] = useState<string | null>(null);

  useEffect(() => {
    if (!isLoading && isAuthenticated) {
      navigate("/", { replace: true });
    }
  }, [isAuthenticated, isLoading, navigate]);

  const loginMutation = useMutation({
    mutationFn: async (data: { email: string; password: string; remember_me?: boolean }) => {
      return apiEndpoints.auth.login(data);
    },
    onSuccess: (data) => {
      setFormError(null);
      login(data.access_token, data.user, rememberMe);
      toast({
        title: "Login successful",
        description: `Welcome back, ${data.user.first_name}!`,
      });
      navigate("/");
    },
    onError: (error: Error) => {
      const message = error.message || "Invalid email/phone or password";
      setFormError(message);
      toast({
        title: "Login failed",
        description: message,
        variant: "destructive",
      });
    },
  });

  const submitLogin = (identifier: string, password: string) => {
    setFormError(null);
    // The backend accepts an email address or a phone number in the `email` field.
    loginMutation.mutate({ email: identifier, password, remember_me: rememberMe });
  };

  const validate = (identifier: string, password: string) => {
    let ok = true;
    const value = identifier.trim();

    if (!value) {
      setEmailError("Email or phone number is required");
      ok = false;
    } else if (!EMAIL_PATTERN.test(value) && !PHONE_PATTERN.test(value)) {
      setEmailError("Enter a valid email address or phone number");
      ok = false;
    } else {
      setEmailError(undefined);
    }

    if (!password) {
      setPasswordError("Password is required");
      ok = false;
    } else {
      setPasswordError(undefined);
    }

    return ok;
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);
    if (!validate(formData.email, formData.password)) {
      return;
    }
    submitLogin(formData.email.trim(), formData.password);
  };

  return (
    <SignInCard
      email={formData.email}
      password={formData.password}
      onEmailChange={(email) => {
        setFormData((prev) => ({ ...prev, email }));
        if (emailError) setEmailError(undefined);
        if (formError) setFormError(null);
      }}
      onPasswordChange={(password) => {
        setFormData((prev) => ({ ...prev, password }));
        if (passwordError) setPasswordError(undefined);
        if (formError) setFormError(null);
      }}
      showPassword={showPassword}
      onTogglePassword={() => setShowPassword((v) => !v)}
      rememberMe={rememberMe}
      onRememberMeChange={setRememberMe}
      isLoading={loginMutation.isPending}
      onSubmit={handleSubmit}
      emailError={emailError}
      passwordError={passwordError}
      formError={formError}
    />
  );
}
