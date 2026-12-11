import React, { useCallback, useEffect, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  NativeModules,
  Platform,
  RefreshControl,
  SafeAreaView,
  ScrollView,
  StyleSheet,
  Switch,
  Text,
  TextInput,
  TouchableOpacity,
  View,
  useWindowDimensions,
} from "react-native";
import Constants from "expo-constants";
import { StatusBar } from "expo-status-bar";

// Tự động lấy IP LAN của laptop từ Expo Go (hostUri / debuggerHost / scriptURL).
function getDefaultApiUrl() {
  const candidates = [
    Constants.expoConfig?.hostUri,
    Constants.manifest2?.extra?.expoGo?.debuggerHost,
    Constants.manifest?.debuggerHost,
    NativeModules?.SourceCode?.scriptURL,
  ];
  for (const raw of candidates) {
    if (typeof raw !== "string" || !raw) continue;
    const cleaned = raw.replace(/^https?:\/\//i, "");
    const host = cleaned.split("/")[0].split(":")[0];
    if (host && host !== "localhost" && host !== "127.0.0.1") {
      return `http://${host}:8000`;
    }
  }
  return "http://192.168.69.198:8000";
}

const DEFAULT_API = getDefaultApiUrl();

async function fetchWithTimeout(url, options = {}, timeoutMs = 6000) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(url, { ...options, signal: controller.signal });
  } finally {
    clearTimeout(timer);
  }
}

const formatVnd = (val) =>
  `${Number(val || 0).toLocaleString("vi-VN")} đ`;

const PALETTE = {
  obsidian: "#0F172A",
  obsidianSoft: "#1E293B",
  gold: "#D4AF37",
  goldLight: "#F3E5AB",
  emerald: "#10B981",
  emeraldDark: "#059669",
  crimson: "#E11D48",
};

function getTheme(dark) {
  if (dark) {
    return {
      isDark: true,
      bg: "#090D16",
      surface: "#111827",
      surfaceAlt: "#1E293B",
      heroBg: "#151E32",
      text: "#F8FAFC",
      textSecondary: "#CBD5E1",
      textMuted: "#64748B",
      border: "#1F2937",
      inputBg: "#0F172A",
      pillBg: "#1E293B",
      pillBorder: "#334155",
      emeraldBg: "rgba(16, 185, 129, 0.16)",
      emeraldBorder: "rgba(16, 185, 129, 0.4)",
      emeraldText: "#6EE7B7",
      crimsonBg: "rgba(225, 29, 72, 0.16)",
      crimsonBorder: "rgba(244, 63, 94, 0.4)",
      crimsonText: "#FDA4AF",
      tabActiveBg: "#1E293B",
      loginBg: "#090D16",
      loginSub: "#94A3B8",
      primaryBtnBg: "#D4AF37",
      primaryBtnText: "#0F172A",
    };
  }
  return {
    isDark: false,
    bg: "#F4F5F7",
    surface: "#FFFFFF",
    surfaceAlt: "#F8FAFC",
    heroBg: "#0F172A",
    text: "#0F172A",
    textSecondary: "#475569",
    textMuted: "#94A3B8",
    border: "#E2E8F0",
    inputBg: "#F8FAFC",
    pillBg: "#F1F5F9",
    pillBorder: "#CBD5E1",
    emeraldBg: "#ECFDF5",
    emeraldBorder: "#A7F3D0",
    emeraldText: "#059669",
    crimsonBg: "#FFF1F2",
    crimsonBorder: "#FECDD3",
    crimsonText: "#E11D48",
    tabActiveBg: "#F8FAFC",
    loginBg: "#0F172A",
    loginSub: "#94A3B8",
    primaryBtnBg: "#0F172A",
    primaryBtnText: "#F3E5AB",
  };
}

function BrandEmblem({ size = 40 }) {
  return (
    <View
      style={{
        width: size,
        height: size,
        borderRadius: size * 0.3,
        backgroundColor: PALETTE.obsidian,
        borderWidth: 1.5,
        borderColor: PALETTE.gold,
        alignItems: "center",
        justifyContent: "center",
        flexShrink: 0,
      }}
    >
      <Text
        style={{
          color: PALETTE.goldLight,
          fontSize: size * 0.48,
          fontWeight: "900",
          letterSpacing: -0.5,
        }}
      >
        P
      </Text>
    </View>
  );
}

function RfidChip() {
  return (
    <View style={styles.chipOuter}>
      <View style={styles.chipLineH} />
      <View style={styles.chipLineV} />
      <View style={styles.chipCore} />
    </View>
  );
}

function NavIcon({ type, active, theme }) {
  const color = active ? theme.text : theme.textMuted;
  const accent = active ? PALETTE.gold : theme.textMuted;

  if (type === "parking") {
    return (
      <View
        style={{
          width: 22,
          height: 22,
          borderRadius: 6,
          borderWidth: 1.8,
          borderColor: active ? PALETTE.gold : theme.textMuted,
          backgroundColor: active ? PALETTE.obsidian : "transparent",
          alignItems: "center",
          justifyContent: "center",
        }}
      >
        <Text
          style={{
            fontSize: 12,
            fontWeight: "900",
            color: active ? PALETTE.goldLight : theme.textMuted,
          }}
        >
          P
        </Text>
      </View>
    );
  }

  if (type === "wallet") {
    return (
      <View
        style={{
          width: 22,
          height: 17,
          borderRadius: 4,
          borderWidth: 1.8,
          borderColor: color,
          justifyContent: "center",
          paddingHorizontal: 3,
        }}
      >
        <View
          style={{
            height: 2.5,
            width: 14,
            backgroundColor: accent,
            borderRadius: 1,
            marginBottom: 3,
          }}
        />
        <View
          style={{
            width: 4,
            height: 4,
            borderRadius: 2,
            backgroundColor: color,
            alignSelf: "flex-end",
          }}
        />
      </View>
    );
  }

  return (
    <View
      style={{
        width: 21,
        height: 21,
        borderRadius: 10.5,
        borderWidth: 1.8,
        borderColor: color,
        alignItems: "center",
        justifyContent: "center",
      }}
    >
      <View
        style={{
          width: 2,
          height: 6,
          backgroundColor: accent,
          borderRadius: 1,
          marginBottom: 2,
        }}
      />
      <View
        style={{
          width: 5,
          height: 2,
          backgroundColor: color,
          borderRadius: 1,
          marginLeft: 3,
          marginTop: -2,
        }}
      />
    </View>
  );
}

export default function App() {
  const { width: screenWidth } = useWindowDimensions();
  const [tab, setTab] = useState("parking"); // parking | wallet | history
  const [darkMode, setDarkMode] = useState(false);
  const [authMode, setAuthMode] = useState("login"); // login | register
  const [apiUrl, setApiUrl] = useState(DEFAULT_API);
  const [studentId, setStudentId] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [regRole, setRegRole] = useState("student"); // student | lecturer
  const [registeredPlate, setRegisteredPlate] = useState("");
  const [vehicleType, setVehicleType] = useState("oto"); // oto | xe_tai
  const [rfidUid, setRfidUid] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [authenticated, setAuthenticated] = useState(false);
  const [showConfig, setShowConfig] = useState(false);
  const [showLoginServer, setShowLoginServer] = useState(false);

  const [slotsData, setSlotsData] = useState({ total: 4, empty: 0, slots: [] });
  const [profile, setProfile] = useState(null);
  const [loading, setLoading] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");

  const theme = getTheme(darkMode);

  const fetchAll = useCallback(
    async (isPull = false) => {
      if (isPull) setRefreshing(true);
      else setLoading(true);
      setErrorMsg("");
      const base = apiUrl.replace(/\/+$/, "");

      try {
        const [slotsRes, profRes] = await Promise.all([
          fetchWithTimeout(`${base}/api/customer/slots`),
          fetchWithTimeout(`${base}/api/customer/login`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ student_id: studentId.trim(), password }),
          }),
        ]);
        if (!slotsRes.ok) throw new Error("Không tải được trạng thái bãi xe");
        setSlotsData(await slotsRes.json());

        if (profRes.ok) {
          setProfile(await profRes.json());
        } else {
          setProfile(null);
          setAuthenticated(false);
          setPassword("");
          setErrorMsg("Phiên đăng nhập không hợp lệ. Vui lòng đăng nhập lại.");
        }
      } catch (e) {
        const reason = e?.name === "AbortError" ? "Quá thời gian chờ" : "Không kết nối được";
        setErrorMsg(`${reason} Backend (${base}). Kiểm tra python app.py & Wi-Fi.`);
      } finally {
        setLoading(false);
        setRefreshing(false);
      }
    },
    [apiUrl, studentId, password]
  );

  useEffect(() => {
    if (!authenticated) return undefined;
    fetchAll();
    const id = setInterval(() => fetchAll(false), 8000);
    return () => clearInterval(id);
  }, [authenticated, fetchAll]);

  const handleLogin = async (demoStudentId = studentId, demoPassword = password) => {
    const loginStudentId = String(demoStudentId || "").trim();
    const loginPassword = String(demoPassword || "");

    if (!loginStudentId) {
      setErrorMsg("Vui lòng nhập mã thành viên.");
      return;
    }
    if (!loginPassword) {
      setErrorMsg("Vui lòng nhập mật khẩu.");
      return;
    }

    setStudentId(loginStudentId);
    setPassword(loginPassword);

    const base = apiUrl.replace(/\/+$/, "");
    setLoading(true);
    setErrorMsg("");
    try {
      const res = await fetchWithTimeout(`${base}/api/customer/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ student_id: loginStudentId, password: loginPassword }),
      });
      const json = await res.json();
      if (!res.ok) throw new Error(json.detail || "Đăng nhập thất bại");
      setProfile(json);
      setAuthenticated(true);
    } catch (e) {
      setProfile(null);
      setAuthenticated(false);
      if (e?.name === "AbortError") {
        setErrorMsg(`Quá thời gian kết nối tới ${base}. Hãy kiểm tra Backend đã chạy chưa và cùng Wi-Fi.`);
      } else if (e?.message === "Network request failed") {
        setErrorMsg(`Không kết nối được tới ${base}. Hãy chạy Backend (python app.py) và kiểm tra IP LAN.`);
      } else {
        setErrorMsg(e.message || "Đăng nhập thất bại");
      }
    } finally {
      setLoading(false);
    }
  };

  const handleRegister = async () => {
    const sid = studentId.trim();
    const name = fullName.trim();
    const plate = registeredPlate.trim().toUpperCase();
    const rfid = rfidUid.trim().toUpperCase();

    if (!sid || sid.length < 3) {
      setErrorMsg("Mã thành viên / MSSV phải có ít nhất 3 ký tự.");
      return;
    }
    if (!name || name.length < 2) {
      setErrorMsg("Vui lòng nhập đầy đủ họ và tên.");
      return;
    }
    if (!plate || plate.length < 4) {
      setErrorMsg("Vui lòng nhập biển số xe hợp lệ (ví dụ: 60D4-11418).");
      return;
    }
    if (!password || password.length < 6) {
      setErrorMsg("Mật khẩu phải có ít nhất 6 ký tự.");
      return;
    }
    if (password !== confirmPassword) {
      setErrorMsg("Mật khẩu xác nhận không khớp.");
      return;
    }

    const base = apiUrl.replace(/\/+$/, "");
    setLoading(true);
    setErrorMsg("");
    try {
      const res = await fetchWithTimeout(`${base}/api/customer/register`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          student_id: sid,
          full_name: name,
          role: regRole,
          registered_plate: plate,
          vehicle_type: vehicleType,
          rfid_uid: rfid || null,
          password,
        }),
      });
      const json = await res.json();
      if (!res.ok) throw new Error(json.detail || "Đăng ký thất bại");
      setProfile(json);
      setAuthenticated(true);
      setAuthMode("login");
      Alert.alert(
        "Đăng ký thành công",
        `Chào mừng ${json.member?.full_name || name}! Mã thẻ RFID: ${json.member?.rfid_uid || "Đã cấp"}.`
      );
    } catch (e) {
      if (e?.name === "AbortError") {
        setErrorMsg(`Quá thời gian kết nối tới ${base}. Hãy kiểm tra Backend đã chạy chưa và cùng Wi-Fi.`);
      } else if (e?.message === "Network request failed") {
        setErrorMsg(`Không kết nối được tới ${base}. Hãy chạy Backend (python app.py) và kiểm tra IP LAN.`);
      } else {
        setErrorMsg(e.message || "Đăng ký thất bại");
      }
    } finally {
      setLoading(false);
    }
  };

  const handleTopup = async (amount) => {
    const base = apiUrl.replace(/\/+$/, "");
    try {
      const res = await fetchWithTimeout(`${base}/api/customer/topup`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ student_id: studentId.trim(), password, amount }),
      });
      if (!res.ok) throw new Error("Nạp tiền thất bại");
      Alert.alert("Thành công", `Đã nạp ${formatVnd(amount)} vào ví.`);
      fetchAll();
    } catch (e) {
      Alert.alert("Lỗi", e.message);
    }
  };

  const handleToggleLock = async (locked) => {
    const base = apiUrl.replace(/\/+$/, "");
    try {
      const res = await fetchWithTimeout(`${base}/api/customer/lock-card`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ student_id: studentId.trim(), password, locked }),
      });
      if (!res.ok) throw new Error("Không cập nhật được trạng thái thẻ");
      fetchAll();
    } catch (e) {
      Alert.alert("Lỗi", e.message);
    }
  };

  const member = profile?.member;
  const sessions = (profile?.sessions || []).filter(
    (session) =>
      member?.registered_plate &&
      (session.plate_in === member.registered_plate || session.plate_out === member.registered_plate)
  );
  const transactions = (profile?.transactions || []).filter(
    (transaction) =>
      transaction.student_id === member?.student_id &&
      transaction.rfid_uid === member?.rfid_uid &&
      (transaction.tx_type === "topup" ||
        !member?.registered_plate ||
        String(transaction.description || "").includes(member.registered_plate))
  );
  const emptySlots = slotsData.slots.filter((slot) => slot.status === "empty");
  const slotWidth = screenWidth >= 700 ? "31.5%" : screenWidth < 360 ? "100%" : "48.2%";
  const totalSlots = Math.max(Number(slotsData.total || 0), 1);
  const availabilityPct = Math.min(100, Math.round((Number(slotsData.empty || 0) / totalSlots) * 100));
  const isCardLocked = Boolean(member?.is_locked || member?.card_locked);

  if (!authenticated) {
    return (
      <SafeAreaView style={[styles.loginSafe, { backgroundColor: theme.loginBg }]}>
        <StatusBar style="light" />
        <ScrollView contentContainerStyle={styles.loginScroll} keyboardShouldPersistTaps="handled">
          <View style={styles.loginWrapper}>
            {/* Theme toggle on login */}
            <TouchableOpacity
              style={styles.loginThemeBtn}
              onPress={() => setDarkMode((v) => !v)}
              activeOpacity={0.8}
            >
              <Text style={styles.loginThemeBtnText}>
                {darkMode ? "☀ Sáng" : "☾ Tối"}
              </Text>
            </TouchableOpacity>

            {/* Luxury Top Brand */}
            <View style={styles.loginBrandHeader}>
              <BrandEmblem size={62} />
              <Text style={styles.loginBrandTag}>SMART PARKING · VIP ACCESS</Text>
              <Text style={styles.loginTitle}>
                {authMode === "login" ? "Chào mừng trở lại" : "Đăng ký thành viên"}
              </Text>
              <Text style={styles.loginSubtitle}>
                {authMode === "login"
                  ? "Quản lý bãi đỗ thông minh, ví điện tử & thẻ RFID"
                  : "Tạo tài khoản mới với đầy đủ thông tin xe & thẻ RFID"}
              </Text>
            </View>

            {/* Elevated Form Card */}
            <View style={[styles.loginCard, { backgroundColor: theme.surface, borderColor: theme.border, borderWidth: darkMode ? 1 : 0 }]}>
              {/* Switch Login / Register */}
              <View style={[styles.authSwitchRow, { backgroundColor: theme.inputBg, borderColor: theme.border }]}>
                <TouchableOpacity
                  style={[
                    styles.authSwitchBtn,
                    authMode === "login" && { backgroundColor: theme.primaryBtnBg },
                  ]}
                  onPress={() => {
                    setAuthMode("login");
                    setErrorMsg("");
                  }}
                  activeOpacity={0.85}
                >
                  <Text
                    style={[
                      styles.authSwitchText,
                      { color: authMode === "login" ? theme.primaryBtnText : theme.textSecondary },
                    ]}
                  >
                    Đăng nhập
                  </Text>
                </TouchableOpacity>
                <TouchableOpacity
                  style={[
                    styles.authSwitchBtn,
                    authMode === "register" && { backgroundColor: theme.primaryBtnBg },
                  ]}
                  onPress={() => {
                    setAuthMode("register");
                    setErrorMsg("");
                  }}
                  activeOpacity={0.85}
                >
                  <Text
                    style={[
                      styles.authSwitchText,
                      { color: authMode === "register" ? theme.primaryBtnText : theme.textSecondary },
                    ]}
                  >
                    Đăng ký
                  </Text>
                </TouchableOpacity>
              </View>

              <Text style={[styles.label, { color: theme.textSecondary }]}>MÃ THÀNH VIÊN / MSSV *</Text>
              <TextInput
                style={[styles.input, { backgroundColor: theme.inputBg, borderColor: theme.border, color: theme.text }]}
                value={studentId}
                onChangeText={setStudentId}
                placeholder="Ví dụ: 24050094"
                placeholderTextColor={theme.textMuted}
                autoCapitalize="none"
              />

              {authMode === "register" && (
                <>
                  <Text style={[styles.label, { color: theme.textSecondary }]}>HỌ VÀ TÊN *</Text>
                  <TextInput
                    style={[styles.input, { backgroundColor: theme.inputBg, borderColor: theme.border, color: theme.text }]}
                    value={fullName}
                    onChangeText={setFullName}
                    placeholder="Ví dụ: Nguyễn Văn An"
                    placeholderTextColor={theme.textMuted}
                  />

                  <Text style={[styles.label, { color: theme.textSecondary }]}>VAI TRÒ *</Text>
                  <View style={styles.optionRow}>
                    {[
                      { id: "student", label: "Sinh viên" },
                      { id: "lecturer", label: "Giảng viên" },
                    ].map((opt) => {
                      const active = regRole === opt.id;
                      return (
                        <TouchableOpacity
                          key={opt.id}
                          style={[
                            styles.optionPill,
                            {
                              backgroundColor: active ? theme.primaryBtnBg : theme.inputBg,
                              borderColor: active ? PALETTE.gold : theme.border,
                            },
                          ]}
                          onPress={() => setRegRole(opt.id)}
                          activeOpacity={0.8}
                        >
                          <Text
                            style={[
                              styles.optionPillText,
                              { color: active ? theme.primaryBtnText : theme.textSecondary },
                            ]}
                          >
                            {opt.label}
                          </Text>
                        </TouchableOpacity>
                      );
                    })}
                  </View>

                  <Text style={[styles.label, { color: theme.textSecondary }]}>BIỂN SỐ XE ĐĂNG KÝ *</Text>
                  <TextInput
                    style={[styles.input, { backgroundColor: theme.inputBg, borderColor: theme.border, color: theme.text }]}
                    value={registeredPlate}
                    onChangeText={setRegisteredPlate}
                    placeholder="Ví dụ: 60D4-11418"
                    placeholderTextColor={theme.textMuted}
                    autoCapitalize="characters"
                  />

                  <Text style={[styles.label, { color: theme.textSecondary }]}>LOẠI XE *</Text>
                  <View style={styles.optionRow}>
                    {[
                      { id: "oto", label: "Ô tô (4–7 chỗ)" },
                      { id: "xe_tai", label: "Xe tải" },
                    ].map((opt) => {
                      const active = vehicleType === opt.id;
                      return (
                        <TouchableOpacity
                          key={opt.id}
                          style={[
                            styles.optionPill,
                            {
                              backgroundColor: active ? theme.primaryBtnBg : theme.inputBg,
                              borderColor: active ? PALETTE.gold : theme.border,
                            },
                          ]}
                          onPress={() => setVehicleType(opt.id)}
                          activeOpacity={0.8}
                        >
                          <Text
                            style={[
                              styles.optionPillText,
                              { color: active ? theme.primaryBtnText : theme.textSecondary },
                            ]}
                          >
                            {opt.label}
                          </Text>
                        </TouchableOpacity>
                      );
                    })}
                  </View>

                  <Text style={[styles.label, { color: theme.textSecondary }]}>MÃ THẺ RFID (TÙY CHỌN)</Text>
                  <TextInput
                    style={[styles.input, { backgroundColor: theme.inputBg, borderColor: theme.border, color: theme.text }]}
                    value={rfidUid}
                    onChangeText={setRfidUid}
                    placeholder="Để trống để hệ thống tự cấp mã thẻ"
                    placeholderTextColor={theme.textMuted}
                    autoCapitalize="characters"
                  />
                </>
              )}

              <Text style={[styles.label, { color: theme.textSecondary }]}>MẬT KHẨU *</Text>
              <TextInput
                style={[styles.input, { backgroundColor: theme.inputBg, borderColor: theme.border, color: theme.text }]}
                value={password}
                onChangeText={setPassword}
                placeholder="Tối thiểu 6 ký tự"
                placeholderTextColor={theme.textMuted}
                secureTextEntry
              />

              {authMode === "register" && (
                <>
                  <Text style={[styles.label, { color: theme.textSecondary }]}>XÁC NHẬN MẬT KHẨU *</Text>
                  <TextInput
                    style={[styles.input, { backgroundColor: theme.inputBg, borderColor: theme.border, color: theme.text }]}
                    value={confirmPassword}
                    onChangeText={setConfirmPassword}
                    placeholder="Nhập lại mật khẩu"
                    placeholderTextColor={theme.textMuted}
                    secureTextEntry
                  />
                </>
              )}

              <TouchableOpacity
                style={styles.serverToggleBtn}
                onPress={() => setShowLoginServer((v) => !v)}
              >
                <Text style={[styles.serverToggleText, { color: theme.textSecondary }]}>
                  {showLoginServer ? "▾ Ẩn cấu hình máy chủ" : `▸ Máy chủ: ${apiUrl} (Chạm để đổi)`}
                </Text>
              </TouchableOpacity>

              {showLoginServer && (
                <View style={[styles.serverBox, { backgroundColor: theme.surfaceAlt, borderColor: theme.border }]}>
                  <Text style={[styles.label, { color: theme.textSecondary }]}>ĐỊA CHỈ BACKEND (IP LAN)</Text>
                  <TextInput
                    style={[styles.input, { marginBottom: 0, backgroundColor: theme.inputBg, borderColor: theme.border, color: theme.text }]}
                    value={apiUrl}
                    onChangeText={setApiUrl}
                    placeholder="http://192.168.69.198:8000"
                    placeholderTextColor={theme.textMuted}
                    autoCapitalize="none"
                    keyboardType="url"
                  />
                </View>
              )}

              {!!errorMsg && (
                <View style={[styles.loginError, { backgroundColor: theme.crimsonBg, borderColor: theme.crimsonBorder }]}>
                  <Text style={[styles.errorText, { color: theme.crimsonText }]}>{errorMsg}</Text>
                </View>
              )}

              <TouchableOpacity
                style={[styles.luxuryBtn, { backgroundColor: theme.primaryBtnBg }, loading && { opacity: 0.65 }]}
                onPress={() => (authMode === "login" ? handleLogin() : handleRegister())}
                disabled={loading}
                activeOpacity={0.85}
              >
                {loading ? (
                  <ActivityIndicator color={theme.primaryBtnText} />
                ) : (
                  <Text style={[styles.luxuryBtnText, { color: theme.primaryBtnText }]}>
                    {authMode === "login" ? "Đăng nhập" : "Hoàn tất đăng ký"}
                  </Text>
                )}
              </TouchableOpacity>

              {authMode === "login" && (
                <>
                  <TouchableOpacity
                    style={[
                      styles.outlineGoldBtn,
                      { backgroundColor: darkMode ? "transparent" : "#FFFDF7" },
                      loading && { opacity: 0.65 },
                    ]}
                    onPress={() => handleLogin("24050094", "123456")}
                    disabled={loading}
                    activeOpacity={0.8}
                  >
                    <Text style={[styles.outlineGoldBtnText, { color: darkMode ? PALETTE.goldLight : PALETTE.obsidian }]}>
                      Đăng nhập nhanh Demo
                    </Text>
                  </TouchableOpacity>

                  <Text style={[styles.demoHint, { color: theme.textMuted }]}>
                    Tài khoản demo: 24050094 · Mật khẩu: 123456
                  </Text>
                </>
              )}
            </View>
          </View>
        </ScrollView>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={[styles.container, { backgroundColor: theme.bg }]}>
      <StatusBar style={darkMode ? "light" : "dark"} />

      {/* Header */}
      <View style={[styles.header, { backgroundColor: theme.surface, borderBottomColor: theme.border }]}>
        <View style={styles.brandRow}>
          <BrandEmblem size={40} />
          <View style={styles.brandTextCol}>
            <Text style={[styles.title, { color: theme.text }]} numberOfLines={1}>
              Smart Parking
            </Text>
            <View style={styles.memberMetaRow}>
              <Text style={[styles.subtitle, { color: theme.textSecondary }]} numberOfLines={1}>
                {member ? member.full_name : "Thành viên"}
              </Text>
              {!!member?.registered_plate && (
                <View style={[styles.platePill, { backgroundColor: theme.pillBg, borderColor: theme.pillBorder }]}>
                  <Text style={[styles.platePillText, { color: theme.text }]}>
                    {member.registered_plate}
                  </Text>
                </View>
              )}
            </View>
          </View>
        </View>

        <View style={styles.headerActions}>
          <TouchableOpacity
            style={[styles.themeBtn, { backgroundColor: theme.pillBg, borderColor: theme.border }]}
            onPress={() => setDarkMode((v) => !v)}
            activeOpacity={0.8}
          >
            <Text style={[styles.themeBtnText, { color: darkMode ? PALETTE.goldLight : PALETTE.obsidian }]}>
              {darkMode ? "☀" : "☾"}
            </Text>
          </TouchableOpacity>

          <TouchableOpacity
            style={[
              styles.configBtn,
              { backgroundColor: theme.pillBg, borderColor: theme.border },
              showConfig && styles.configBtnActive,
            ]}
            onPress={() => setShowConfig((v) => !v)}
            activeOpacity={0.8}
          >
            <Text style={[styles.configBtnText, { color: theme.text }, showConfig && { color: PALETTE.goldLight }]}>
              {showConfig ? "Đóng" : "Cài đặt"}
            </Text>
          </TouchableOpacity>
        </View>
      </View>

      {/* Khung cấu hình Backend & Giao diện sau đăng nhập */}
      {showConfig && (
        <View style={[styles.configDrawer, { backgroundColor: theme.surface, borderBottomColor: theme.border }]}>
          <View style={[styles.themeSwitchRow, { borderBottomColor: theme.border }]}>
            <View style={{ flex: 1, paddingRight: 10 }}>
              <Text style={[styles.themeSwitchTitle, { color: theme.text }]}>Giao diện tối (Dark Mode)</Text>
              <Text style={[styles.muted, { color: theme.textSecondary }]}>
                Chuyển đổi linh hoạt giữa nền sáng và tối
              </Text>
            </View>
            <Switch
              value={darkMode}
              onValueChange={setDarkMode}
              trackColor={{ false: "#CBD5E1", true: PALETTE.gold }}
              thumbColor={darkMode ? PALETTE.obsidian : "#FFFFFF"}
            />
          </View>

          <Text style={[styles.label, { color: theme.textSecondary, marginTop: 12 }]}>
            ĐỊA CHỈ BACKEND (IP LAN LAPTOP)
          </Text>
          <TextInput
            style={[styles.input, { backgroundColor: theme.inputBg, borderColor: theme.border, color: theme.text }]}
            value={apiUrl}
            onChangeText={setApiUrl}
            placeholder="http://192.168.69.198:8000"
            placeholderTextColor={theme.textMuted}
            autoCapitalize="none"
          />
          <View style={styles.rowGap}>
            <TouchableOpacity
              style={[styles.luxuryBtn, { flex: 1, marginTop: 0, backgroundColor: theme.primaryBtnBg }]}
              onPress={() => fetchAll(false)}
              activeOpacity={0.85}
            >
              <Text style={[styles.luxuryBtnText, { color: theme.primaryBtnText }]}>Đồng bộ dữ liệu</Text>
            </TouchableOpacity>
            <TouchableOpacity
              style={[styles.dangerBtn, { flex: 1, backgroundColor: theme.crimsonBg, borderColor: theme.crimsonBorder }]}
              onPress={() => {
                setPassword("");
                setProfile(null);
                setAuthenticated(false);
                setShowConfig(false);
                setTab("parking");
                setErrorMsg("");
              }}
              activeOpacity={0.85}
            >
              <Text style={[styles.dangerBtnText, { color: theme.crimsonText }]}>Đăng xuất</Text>
            </TouchableOpacity>
          </View>
        </View>
      )}

      {!!errorMsg && (
        <View style={[styles.errorBanner, { backgroundColor: theme.crimsonBg, borderBottomColor: theme.crimsonBorder }]}>
          <Text style={[styles.errorText, { color: theme.crimsonText }]}>{errorMsg}</Text>
        </View>
      )}

      <ScrollView
        style={styles.scroll}
        contentContainerStyle={{ paddingBottom: 28, paddingTop: 14 }}
        showsVerticalScrollIndicator={false}
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={() => fetchAll(true)} tintColor={PALETTE.gold} />
        }
      >
        {loading && !refreshing && (
          <ActivityIndicator color={PALETTE.gold} style={{ marginBottom: 12 }} />
        )}

        {/* TAB 1: BÃI XE */}
        {tab === "parking" && (
          <>
            <View style={[styles.obsidianHero, { backgroundColor: theme.heroBg }]}>
              <View style={styles.heroGlowCircle} />
              <View style={styles.heroTopRow}>
                <Text style={styles.heroOverline}>TRẠNG THÁI BÃI ĐỖ</Text>
                <View style={styles.liveBadge}>
                  <View style={styles.liveDot} />
                  <Text style={styles.liveText}>TRỰC TIẾP · 8S</Text>
                </View>
              </View>

              <View style={styles.heroMetricRow}>
                <Text style={styles.heroBigNumber}>{slotsData.empty}</Text>
                <Text style={styles.heroSlash}> / {slotsData.total} ô trống</Text>
              </View>

              <View style={styles.progressTrack}>
                <View style={[styles.progressFill, { width: `${availabilityPct}%` }]} />
              </View>

              <Text style={styles.heroSubHint}>
                Hiển thị các vị trí sẵn sàng đón xe · Kéo xuống để làm mới ngay
              </Text>
            </View>

            <View style={styles.sectionHeaderRow}>
              <Text style={[styles.sectionHeading, { color: theme.text }]}>Vị trí còn trống</Text>
              <Text style={[styles.sectionCount, { color: theme.textSecondary }]}>{emptySlots.length} vị trí</Text>
            </View>

            <View style={styles.slotGrid}>
              {emptySlots.length === 0 ? (
                <View style={[styles.card, styles.noSlotCard, { backgroundColor: theme.surface, borderColor: theme.border }]}>
                  <View style={[styles.emptyIconCircle, { backgroundColor: theme.crimsonBg }]}>
                    <Text style={{ color: theme.crimsonText, fontWeight: "900", fontSize: 16 }}>!</Text>
                  </View>
                  <Text style={[styles.noSlotTitle, { color: theme.text }]}>Hiện không còn ô trống</Text>
                  <Text style={[styles.mutedCenter, { color: theme.textSecondary }]}>
                    Toàn bộ ô đỗ đã kín. Vui lòng chờ khi có xe rời bãi.
                  </Text>
                </View>
              ) : (
                emptySlots.map((slot) => (
                  <View
                    key={slot.slot_id}
                    style={[
                      styles.slotCard,
                      { width: slotWidth, backgroundColor: theme.surface, borderColor: theme.border },
                    ]}
                  >
                    <View style={styles.slotTopBar}>
                      <View style={styles.slotBadge}>
                        <Text style={styles.slotBadgeText}>P</Text>
                      </View>
                      <View style={[styles.slotReadyPill, { backgroundColor: theme.emeraldBg, borderColor: theme.emeraldBorder }]}>
                        <Text style={[styles.slotReadyText, { color: theme.emeraldText }]}>SẴN SÀNG</Text>
                      </View>
                    </View>
                    <Text style={[styles.slotName, { color: theme.text }]}>{slot.slot_name}</Text>
                    <Text style={[styles.slotDesc, { color: theme.textMuted }]}>Có thể di chuyển vào</Text>
                  </View>
                ))
              )}
            </View>

            <View style={[styles.card, { backgroundColor: theme.surface, borderColor: theme.border }]}>
              <Text style={[styles.sectionTitle, { color: theme.text }]}>Bảng giá dịch vụ</Text>
              <View style={styles.priceRow}>
                <View>
                  <Text style={[styles.priceName, { color: theme.text }]}>Ô tô (4–7 chỗ)</Text>
                  <Text style={[styles.muted, { color: theme.textSecondary }]}>Tiêu chuẩn theo giờ</Text>
                </View>
                <View style={[styles.priceBadge, { backgroundColor: theme.surfaceAlt, borderColor: theme.border }]}>
                  <Text style={[styles.priceVal, { color: theme.text }]}>10.000 đ / giờ</Text>
                </View>
              </View>
              <View style={[styles.divider, { backgroundColor: theme.border }]} />
              <View style={styles.priceRow}>
                <View>
                  <Text style={[styles.priceName, { color: theme.text }]}>Xe tải</Text>
                  <Text style={[styles.muted, { color: theme.textSecondary }]}>Khu vực tải trọng lớn</Text>
                </View>
                <View style={[styles.priceBadge, { backgroundColor: theme.surfaceAlt, borderColor: theme.border }]}>
                  <Text style={[styles.priceVal, { color: theme.text }]}>15.000 đ / giờ</Text>
                </View>
              </View>
            </View>
          </>
        )}

        {/* TAB 2: VÍ & THẺ */}
        {tab === "wallet" && (
          <>
            {/* Virtual Luxury RFID Membership Card */}
            <View style={[styles.vipCard, { backgroundColor: theme.heroBg }]}>
              <View style={styles.vipCardDeco1} />
              <View style={styles.vipCardDeco2} />

              <View style={styles.vipTopRow}>
                <RfidChip />
                <View style={[styles.cardStatusPill, isCardLocked && styles.cardStatusLocked]}>
                  <Text style={[styles.cardStatusText, isCardLocked && { color: "#FDA4AF" }]}>
                    {isCardLocked ? "ĐÃ KHÓA THẺ" : "ĐANG HOẠT ĐỘNG"}
                  </Text>
                </View>
              </View>

              <Text style={styles.vipBalanceLabel}>SỐ DƯ VÍ THÀNH VIÊN</Text>
              <Text style={styles.vipBalanceValue}>
                {member ? formatVnd(member.balance) : "—"}
              </Text>

              <View style={styles.vipFooterRow}>
                <View style={{ flex: 1, paddingRight: 8 }}>
                  <Text style={styles.vipMetaLabel}>CHỦ THẺ</Text>
                  <Text style={styles.vipMetaValue} numberOfLines={1}>
                    {member ? member.full_name.toUpperCase() : "KHÁCH HÀNG"}
                  </Text>
                </View>
                <View style={{ alignItems: "flex-end" }}>
                  <Text style={styles.vipMetaLabel}>MÃ THẺ RFID</Text>
                  <Text style={styles.vipRfidCode}>
                    {member ? member.rfid_uid : "CHƯA KẾT NỐI"}
                  </Text>
                </View>
              </View>
            </View>

            <View style={[styles.card, { backgroundColor: theme.surface, borderColor: theme.border }]}>
              <Text style={[styles.sectionTitle, { color: theme.text }]}>Nạp tiền nhanh vào ví</Text>
              <Text style={[styles.muted, { color: theme.textSecondary, marginBottom: 12 }]}>
                Chọn mệnh giá để cộng trực tiếp vào số dư thành viên
              </Text>
              <View style={styles.rowGap}>
                <TouchableOpacity
                  style={[styles.topupBtnSecondary, { backgroundColor: theme.surfaceAlt, borderColor: theme.border }]}
                  onPress={() => handleTopup(50000)}
                  activeOpacity={0.8}
                >
                  <Text style={[styles.topupBtnSecondaryText, { color: theme.text }]}>+ 50.000 đ</Text>
                </TouchableOpacity>
                <TouchableOpacity
                  style={[styles.topupBtnPrimary, { backgroundColor: theme.primaryBtnBg }]}
                  onPress={() => handleTopup(100000)}
                  activeOpacity={0.85}
                >
                  <Text style={[styles.topupBtnPrimaryText, { color: theme.primaryBtnText }]}>+ 100.000 đ</Text>
                </TouchableOpacity>
              </View>
            </View>

            <View style={[styles.card, { backgroundColor: theme.surface, borderColor: theme.border }]}>
              <View style={styles.lockRow}>
                <View style={[styles.lockIconBox, { backgroundColor: theme.pillBg }]}>
                  <Text style={{ fontSize: 16, fontWeight: "900", color: isCardLocked ? PALETTE.crimson : theme.text }}>
                    {isCardLocked ? "✕" : "✓"}
                  </Text>
                </View>
                <View style={{ flex: 1, paddingHorizontal: 12 }}>
                  <Text style={[styles.sectionTitle, { color: theme.text }]}>Khóa thẻ RFID khẩn cấp</Text>
                  <Text style={[styles.muted, { color: theme.textSecondary }]}>
                    Bật khóa ngay khi thất lạc thẻ để chặn quẹt qua cổng tự động
                  </Text>
                </View>
                <Switch
                  value={isCardLocked}
                  onValueChange={handleToggleLock}
                  trackColor={{ false: darkMode ? "#334155" : "#CBD5E1", true: PALETTE.crimson }}
                  thumbColor="#FFFFFF"
                />
              </View>
            </View>
          </>
        )}

        {/* TAB 3: LỊCH SỬ */}
        {tab === "history" && (
          <>
            <View style={[styles.card, { backgroundColor: theme.surface, borderColor: theme.border }]}>
              <View style={styles.sectionHeaderInline}>
                <Text style={[styles.sectionTitle, { color: theme.text }]}>Lượt gửi xe gần đây</Text>
                <Text style={[styles.sectionCount, { color: theme.textSecondary }]}>{sessions.length} lượt</Text>
              </View>
              {sessions.length === 0 ? (
                <Text style={[styles.muted, { color: theme.textSecondary }]}>Chưa có lượt gửi nào được ghi nhận.</Text>
              ) : (
                sessions.map((s, idx) => {
                  const isDone = s.status === "completed";
                  return (
                    <View
                      key={s.id}
                      style={[
                        styles.listItem,
                        { borderBottomColor: theme.border },
                        idx === sessions.length - 1 && { borderBottomWidth: 0, paddingBottom: 2 },
                      ]}
                    >
                      <View style={{ flex: 1, paddingRight: 10 }}>
                        <View style={styles.itemTopRow}>
                          <Text style={[styles.itemTitle, { color: theme.text }]}>{s.plate_out || s.plate_in}</Text>
                          <View
                            style={[
                              styles.statusTag,
                              { backgroundColor: isDone ? theme.pillBg : theme.emeraldBg },
                            ]}
                          >
                            <Text style={[styles.statusTagText, { color: isDone ? theme.textSecondary : theme.emeraldText }]}>
                              {isDone ? "Đã ra" : "Đang gửi"}
                            </Text>
                          </View>
                        </View>
                        <Text style={[styles.muted, { color: theme.textSecondary }]}>Vào bãi: {s.time_in}</Text>
                      </View>
                      <Text style={[styles.feeText, { color: theme.text }]}>{formatVnd(s.fee)}</Text>
                    </View>
                  );
                })
              )}
            </View>

            <View style={[styles.card, { backgroundColor: theme.surface, borderColor: theme.border }]}>
              <View style={styles.sectionHeaderInline}>
                <Text style={[styles.sectionTitle, { color: theme.text }]}>Lịch sử giao dịch ví</Text>
                <Text style={[styles.sectionCount, { color: theme.textSecondary }]}>{transactions.length} giao dịch</Text>
              </View>
              {transactions.length === 0 ? (
                <Text style={[styles.muted, { color: theme.textSecondary }]}>Chưa có giao dịch phát sinh.</Text>
              ) : (
                transactions.map((t, idx) => {
                  const isPlus = t.amount >= 0;
                  return (
                    <View
                      key={t.id}
                      style={[
                        styles.listItem,
                        { borderBottomColor: theme.border },
                        idx === transactions.length - 1 && { borderBottomWidth: 0, paddingBottom: 2 },
                      ]}
                    >
                      <View style={{ flex: 1, paddingRight: 10 }}>
                        <Text style={[styles.itemTitle, { color: theme.text }]}>{t.description}</Text>
                        <Text style={[styles.muted, { color: theme.textSecondary }]}>{t.created_at}</Text>
                      </View>
                      <Text
                        style={[
                          styles.feeText,
                          { color: isPlus ? theme.emeraldText : theme.crimsonText },
                        ]}
                      >
                        {isPlus ? "+" : ""}
                        {formatVnd(t.amount)}
                      </Text>
                    </View>
                  );
                })
              )}
            </View>
          </>
        )}
      </ScrollView>

      {/* Bottom Tab Bar */}
      <View style={[styles.tabBar, { backgroundColor: theme.surface, borderTopColor: theme.border }]}>
        {[
          { id: "parking", label: "Bãi xe" },
          { id: "wallet", label: "Ví & Thẻ" },
          { id: "history", label: "Lịch sử" },
        ].map((item) => {
          const active = tab === item.id;
          return (
            <TouchableOpacity
              key={item.id}
              style={[
                styles.tabItem,
                active && { backgroundColor: theme.tabActiveBg, borderWidth: 1, borderColor: theme.border },
              ]}
              onPress={() => setTab(item.id)}
              activeOpacity={0.8}
            >
              <NavIcon type={item.id} active={active} theme={theme} />
              <Text
                style={[
                  styles.tabText,
                  { color: active ? theme.text : theme.textMuted },
                  active && { fontWeight: "800" },
                ]}
              >
                {item.label}
              </Text>
            </TouchableOpacity>
          );
        })}
      </View>
    </SafeAreaView>
  );
}

const cardShadow = Platform.select({
  ios: {
    shadowColor: "#0F172A",
    shadowOffset: { width: 0, height: 6 },
    shadowOpacity: 0.06,
    shadowRadius: 14,
  },
  android: {
    elevation: 3,
  },
  default: {
    boxShadow: "0px 6px 18px rgba(15, 23, 42, 0.06)",
  },
});

const styles = StyleSheet.create({
  container: { flex: 1 },

  /* Login */
  loginSafe: { flex: 1 },
  loginScroll: {
    flexGrow: 1,
    justifyContent: "center",
    paddingHorizontal: 18,
    paddingVertical: 28,
  },
  loginWrapper: {
    width: "100%",
    maxWidth: 440,
    alignSelf: "center",
  },
  loginThemeBtn: {
    alignSelf: "flex-end",
    backgroundColor: "rgba(255,255,255,0.1)",
    borderWidth: 1,
    borderColor: "rgba(212, 175, 55, 0.45)",
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 20,
    marginBottom: 8,
  },
  loginThemeBtnText: {
    color: PALETTE.goldLight,
    fontSize: 12,
    fontWeight: "700",
  },
  loginBrandHeader: {
    alignItems: "center",
    marginBottom: 22,
  },
  loginBrandTag: {
    color: PALETTE.gold,
    fontSize: 11,
    fontWeight: "800",
    letterSpacing: 1.8,
    marginTop: 14,
  },
  loginTitle: {
    color: "#FFFFFF",
    fontSize: 25,
    fontWeight: "800",
    marginTop: 6,
    letterSpacing: -0.3,
  },
  loginSubtitle: {
    color: "#94A3B8",
    fontSize: 13,
    textAlign: "center",
    marginTop: 5,
  },
  loginCard: {
    borderRadius: 20,
    padding: 20,
    ...cardShadow,
  },
  authSwitchRow: {
    flexDirection: "row",
    borderRadius: 12,
    borderWidth: 1,
    padding: 4,
    marginBottom: 16,
    gap: 4,
  },
  authSwitchBtn: {
    flex: 1,
    paddingVertical: 9,
    borderRadius: 9,
    alignItems: "center",
  },
  authSwitchText: {
    fontSize: 13,
    fontWeight: "800",
  },
  optionRow: {
    flexDirection: "row",
    gap: 8,
    marginBottom: 12,
  },
  optionPill: {
    flex: 1,
    borderWidth: 1,
    borderRadius: 10,
    paddingVertical: 10,
    alignItems: "center",
  },
  optionPillText: {
    fontSize: 12.5,
    fontWeight: "700",
  },
  serverToggleBtn: {
    alignSelf: "flex-start",
    paddingVertical: 4,
    marginBottom: 8,
  },
  serverToggleText: {
    fontSize: 12,
    fontWeight: "700",
  },
  serverBox: {
    borderRadius: 12,
    padding: 12,
    borderWidth: 1,
    marginBottom: 12,
  },
  loginError: {
    borderWidth: 1,
    borderRadius: 10,
    padding: 10,
    marginBottom: 12,
  },
  luxuryBtn: {
    borderRadius: 12,
    paddingVertical: 14,
    paddingHorizontal: 16,
    alignItems: "center",
    justifyContent: "center",
    marginTop: 4,
  },
  luxuryBtnText: {
    fontSize: 14.5,
    fontWeight: "800",
    letterSpacing: 0.3,
  },
  outlineGoldBtn: {
    borderWidth: 1.2,
    borderColor: PALETTE.gold,
    borderRadius: 12,
    paddingVertical: 13,
    paddingHorizontal: 16,
    alignItems: "center",
    marginTop: 10,
  },
  outlineGoldBtnText: {
    fontSize: 13.5,
    fontWeight: "700",
  },
  demoHint: {
    fontSize: 11.5,
    textAlign: "center",
    marginTop: 14,
  },

  /* Header - chống che/chồng lấn chữ */
  header: {
    paddingHorizontal: 14,
    paddingTop: Platform.OS === "android" ? 28 : 10,
    paddingBottom: 12,
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    borderBottomWidth: 1,
  },
  brandRow: {
    flexDirection: "row",
    alignItems: "center",
    flex: 1,
    minWidth: 0,
    marginRight: 8,
  },
  brandTextCol: {
    flex: 1,
    minWidth: 0,
    marginLeft: 10,
  },
  title: { fontSize: 17, fontWeight: "800", letterSpacing: -0.2 },
  memberMetaRow: {
    flexDirection: "row",
    alignItems: "center",
    marginTop: 3,
    gap: 6,
  },
  subtitle: {
    flexShrink: 1,
    fontSize: 12,
    fontWeight: "600",
  },
  platePill: {
    flexShrink: 0,
    borderWidth: 1,
    paddingHorizontal: 7,
    paddingVertical: 2,
    borderRadius: 6,
  },
  platePillText: { fontSize: 10.5, fontWeight: "800" },
  headerActions: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    flexShrink: 0,
  },
  themeBtn: {
    width: 36,
    height: 36,
    borderRadius: 10,
    borderWidth: 1,
    alignItems: "center",
    justifyContent: "center",
  },
  themeBtnText: { fontSize: 16, fontWeight: "700" },
  configBtn: {
    paddingHorizontal: 11,
    height: 36,
    justifyContent: "center",
    borderRadius: 10,
    borderWidth: 1,
  },
  configBtnActive: {
    backgroundColor: PALETTE.obsidian,
    borderColor: PALETTE.gold,
  },
  configBtnText: { fontSize: 12, fontWeight: "700" },

  configDrawer: {
    paddingHorizontal: 16,
    paddingVertical: 14,
    borderBottomWidth: 1,
  },
  themeSwitchRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingBottom: 12,
    borderBottomWidth: 1,
  },
  themeSwitchTitle: { fontSize: 14, fontWeight: "800", marginBottom: 2 },

  scroll: { flex: 1, paddingHorizontal: 16 },

  /* Cards & Common */
  card: {
    borderWidth: 1,
    borderRadius: 16,
    padding: 16,
    marginBottom: 14,
    ...cardShadow,
  },
  label: {
    fontSize: 11,
    fontWeight: "800",
    letterSpacing: 0.7,
    marginBottom: 6,
  },
  input: {
    borderWidth: 1,
    borderRadius: 11,
    paddingHorizontal: 13,
    paddingVertical: 11,
    fontSize: 13.5,
    marginBottom: 12,
  },
  rowGap: { flexDirection: "row", gap: 10, alignItems: "center" },
  dangerBtn: {
    borderWidth: 1,
    borderRadius: 12,
    paddingVertical: 14,
    paddingHorizontal: 14,
    alignItems: "center",
  },
  dangerBtnText: { fontSize: 14, fontWeight: "800" },
  errorBanner: {
    borderBottomWidth: 1,
    paddingVertical: 9,
    paddingHorizontal: 16,
  },
  errorText: { fontSize: 12.5, fontWeight: "600", textAlign: "center" },

  /* Tab 1: Parking */
  obsidianHero: {
    borderRadius: 20,
    padding: 20,
    marginBottom: 16,
    overflow: "hidden",
    borderWidth: 1,
    borderColor: "rgba(212, 175, 55, 0.35)",
    ...cardShadow,
  },
  heroGlowCircle: {
    position: "absolute",
    right: -35,
    top: -35,
    width: 140,
    height: 140,
    borderRadius: 70,
    backgroundColor: "rgba(212, 175, 55, 0.12)",
  },
  heroTopRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 12,
  },
  heroOverline: {
    color: PALETTE.gold,
    fontSize: 11,
    fontWeight: "800",
    letterSpacing: 1.2,
  },
  liveBadge: {
    flexDirection: "row",
    alignItems: "center",
    backgroundColor: "rgba(16, 185, 129, 0.16)",
    paddingHorizontal: 9,
    paddingVertical: 4,
    borderRadius: 20,
    gap: 5,
  },
  liveDot: { width: 6, height: 6, borderRadius: 3, backgroundColor: PALETTE.emerald },
  liveText: { color: "#6EE7B7", fontSize: 10, fontWeight: "800", letterSpacing: 0.5 },
  heroMetricRow: { flexDirection: "row", alignItems: "baseline", marginBottom: 12 },
  heroBigNumber: { color: "#FFFFFF", fontSize: 38, fontWeight: "900", letterSpacing: -1 },
  heroSlash: { color: "#CBD5E1", fontSize: 16, fontWeight: "600" },
  progressTrack: {
    height: 6,
    backgroundColor: "rgba(255,255,255,0.12)",
    borderRadius: 4,
    overflow: "hidden",
    marginBottom: 10,
  },
  progressFill: {
    height: "100%",
    backgroundColor: PALETTE.gold,
    borderRadius: 4,
  },
  heroSubHint: { color: "#94A3B8", fontSize: 11.5 },

  sectionHeaderRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 10,
    paddingHorizontal: 2,
  },
  sectionHeading: { fontSize: 15.5, fontWeight: "800" },
  sectionCount: { fontSize: 12, fontWeight: "700" },
  slotGrid: { flexDirection: "row", flexWrap: "wrap", justifyContent: "space-between", marginBottom: 4 },
  slotCard: {
    borderWidth: 1,
    borderLeftWidth: 4,
    borderLeftColor: PALETTE.emerald,
    borderRadius: 14,
    padding: 14,
    marginBottom: 11,
    ...cardShadow,
  },
  slotTopBar: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 10,
  },
  slotBadge: {
    width: 26,
    height: 26,
    borderRadius: 8,
    backgroundColor: PALETTE.obsidian,
    alignItems: "center",
    justifyContent: "center",
    borderWidth: 1,
    borderColor: "rgba(212, 175, 55, 0.45)",
  },
  slotBadgeText: { color: PALETTE.goldLight, fontSize: 12.5, fontWeight: "900" },
  slotReadyPill: {
    borderWidth: 1,
    paddingHorizontal: 7,
    paddingVertical: 2,
    borderRadius: 6,
  },
  slotReadyText: { fontSize: 9.5, fontWeight: "800" },
  slotName: { fontSize: 16, fontWeight: "800", marginBottom: 2 },
  slotDesc: { fontSize: 11.5 },

  noSlotCard: { width: "100%", alignItems: "center", paddingVertical: 24 },
  emptyIconCircle: {
    width: 40,
    height: 40,
    borderRadius: 20,
    alignItems: "center",
    justifyContent: "center",
    marginBottom: 10,
  },
  noSlotTitle: { fontSize: 15, fontWeight: "800", marginBottom: 4 },
  mutedCenter: { fontSize: 12.5, textAlign: "center" },

  sectionTitle: { fontSize: 15, fontWeight: "800", marginBottom: 4 },
  priceRow: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", paddingVertical: 10 },
  priceName: { fontSize: 14, fontWeight: "700", marginBottom: 2 },
  priceBadge: {
    borderWidth: 1,
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: 8,
  },
  priceVal: { fontSize: 13, fontWeight: "800" },
  divider: { height: 1 },
  muted: { fontSize: 12 },

  /* Tab 2: VIP Wallet Card */
  vipCard: {
    borderRadius: 22,
    padding: 20,
    marginBottom: 14,
    overflow: "hidden",
    borderWidth: 1,
    borderColor: "rgba(212, 175, 55, 0.45)",
    ...cardShadow,
  },
  vipCardDeco1: {
    position: "absolute",
    right: -40,
    top: -40,
    width: 150,
    height: 150,
    borderRadius: 75,
    backgroundColor: "rgba(212, 175, 55, 0.10)",
  },
  vipCardDeco2: {
    position: "absolute",
    left: -30,
    bottom: -50,
    width: 130,
    height: 130,
    borderRadius: 65,
    backgroundColor: "rgba(16, 185, 129, 0.08)",
  },
  vipTopRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 20,
  },
  chipOuter: {
    width: 40,
    height: 28,
    borderRadius: 6,
    backgroundColor: "#E5C158",
    borderWidth: 1,
    borderColor: "#B8860B",
    alignItems: "center",
    justifyContent: "center",
    overflow: "hidden",
  },
  chipLineH: { position: "absolute", width: "100%", height: 1, backgroundColor: "rgba(15, 23, 42, 0.3)" },
  chipLineV: { position: "absolute", height: "100%", width: 1, backgroundColor: "rgba(15, 23, 42, 0.3)" },
  chipCore: {
    width: 14,
    height: 12,
    borderRadius: 3,
    borderWidth: 1,
    borderColor: "rgba(15, 23, 42, 0.45)",
    backgroundColor: "#F3E5AB",
  },
  cardStatusPill: {
    backgroundColor: "rgba(16, 185, 129, 0.18)",
    borderWidth: 1,
    borderColor: "rgba(16, 185, 129, 0.45)",
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 20,
  },
  cardStatusLocked: {
    backgroundColor: "rgba(225, 29, 72, 0.22)",
    borderColor: "rgba(244, 63, 94, 0.55)",
  },
  cardStatusText: { color: "#6EE7B7", fontSize: 10, fontWeight: "800", letterSpacing: 0.6 },
  vipBalanceLabel: { color: "#94A3B8", fontSize: 10.5, fontWeight: "800", letterSpacing: 1.2 },
  vipBalanceValue: { color: "#FFFFFF", fontSize: 30, fontWeight: "900", marginTop: 4, marginBottom: 20 },
  vipFooterRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "flex-end",
    borderTopWidth: 1,
    borderTopColor: "rgba(255,255,255,0.12)",
    paddingTop: 12,
  },
  vipMetaLabel: { color: "#94A3B8", fontSize: 9.5, fontWeight: "700", letterSpacing: 0.8 },
  vipMetaValue: { color: PALETTE.goldLight, fontSize: 13, fontWeight: "800", marginTop: 2 },
  vipRfidCode: { color: "#E2E8F0", fontSize: 13, fontWeight: "700", marginTop: 2, letterSpacing: 0.6 },

  topupBtnPrimary: {
    flex: 1,
    borderRadius: 12,
    paddingVertical: 14,
    alignItems: "center",
    borderWidth: 1,
    borderColor: PALETTE.gold,
  },
  topupBtnPrimaryText: { fontSize: 14, fontWeight: "800" },
  topupBtnSecondary: {
    flex: 1,
    borderRadius: 12,
    paddingVertical: 14,
    alignItems: "center",
    borderWidth: 1,
  },
  topupBtnSecondaryText: { fontSize: 14, fontWeight: "800" },

  lockRow: { flexDirection: "row", alignItems: "center" },
  lockIconBox: {
    width: 42,
    height: 42,
    borderRadius: 12,
    alignItems: "center",
    justifyContent: "center",
  },

  /* Tab 3: History */
  sectionHeaderInline: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 10,
  },
  listItem: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    paddingVertical: 12,
    borderBottomWidth: 1,
  },
  itemTopRow: { flexDirection: "row", alignItems: "center", gap: 8, marginBottom: 3 },
  itemTitle: { fontSize: 13.5, fontWeight: "800" },
  statusTag: { paddingHorizontal: 7, paddingVertical: 2, borderRadius: 6 },
  statusTagText: { fontSize: 10.5, fontWeight: "700" },
  feeText: { fontSize: 13.5, fontWeight: "800" },

  /* Bottom Tab Bar */
  tabBar: {
    flexDirection: "row",
    borderTopWidth: 1,
    paddingTop: 8,
    paddingBottom: Platform.OS === "ios" ? 10 : 9,
    paddingHorizontal: 14,
    gap: 8,
  },
  tabItem: {
    flex: 1,
    paddingVertical: 7,
    borderRadius: 12,
    alignItems: "center",
    justifyContent: "center",
    gap: 4,
  },
  tabText: { fontSize: 11.5, fontWeight: "700" },
});
