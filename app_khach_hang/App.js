import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  NativeModules,
  Platform,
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
import { SafeAreaProvider, SafeAreaView, initialWindowMetrics } from "react-native-safe-area-context";
import TopupFlow, { formatVnd, topupReference } from "./TopupFlow";

const APP_NAME = "Bãi Xe Ngoài Trời";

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
  return Platform.OS === "web" ? "http://127.0.0.1:8000" : "http://192.168.69.198:8000";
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

const BRAND_PURPLE = "#6843BC";

function getTheme(dark) {
  if (dark) {
    return {
      isDark: true,
      bg: "#1A1728",
      surface: "#252136",
      surfaceAlt: "#2C2740",
      text: "#F8F1FF",
      textSecondary: "#D4C8E5",
      textMuted: "#BCACD1",
      border: "#493E5C",
      inputBg: "#1F1B31",
      lilacBg: "#382950",
      lilacBorder: "#624A83",
      lilacText: "#DFC8FF",
      peachBg: "#473035",
      peachBorder: "#68444C",
      peachText: "#FFCEB7",
      pinkBg: "#4E3048",
      pinkText: "#FFD0E7",
      emeraldBg: "#1E423D",
      emeraldBorder: "#3C655C",
      emeraldText: "#ABEDD3",
      crimsonBg: "#532D43",
      crimsonBorder: "#81506B",
      crimsonText: "#FFC6DD",
      progressTrack: "#584173",
      primaryBtnBg: "#D8B9FF",
      primaryBtnText: "#2C1946",
      accent: "#D8B9FF",
    };
  }
  return {
    isDark: false,
    bg: "#FAF8FF",
    surface: "#FFFFFF",
    surfaceAlt: "#F6F1FB",
    text: "#2B2444",
    textSecondary: "#605672",
    textMuted: "#6E627E",
    border: "#E7DEEF",
    inputBg: "#FCF9FF",
    lilacBg: "#EEE4FF",
    lilacBorder: "#DECAF9",
    lilacText: "#6038A5",
    peachBg: "#FFE8D8",
    peachBorder: "#F1CDBB",
    peachText: "#803A30",
    pinkBg: "#FCE4EF",
    pinkText: "#85325D",
    emeraldBg: "#D9F3E7",
    emeraldBorder: "#B4DFCD",
    emeraldText: "#16654C",
    crimsonBg: "#FCE4EF",
    crimsonBorder: "#F2C2D8",
    crimsonText: "#8A3057",
    progressTrack: "#D9C3F0",
    primaryBtnBg: BRAND_PURPLE,
    primaryBtnText: "#FFFFFF",
    accent: BRAND_PURPLE,
  };
}

function BrandEmblem({ size = 40 }) {
  return (
    <View
      style={{
        width: size,
        height: size,
        borderRadius: size * 0.3,
        borderBottomLeftRadius: size * 0.14,
        backgroundColor: BRAND_PURPLE,
        alignItems: "center",
        justifyContent: "center",
        flexShrink: 0,
      }}
    >
      <Text
        style={{
          color: "#FFFFFF",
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

function ParkingCar() {
  return (
    <View style={styles.carIllustration} accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
      <View style={styles.carWindow} />
      <View style={styles.carBody} />
      <View style={styles.carLight} />
      <View style={[styles.carWheel, styles.carRearWheel]} />
      <View style={[styles.carWheel, styles.carFrontWheel]} />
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

function NavIcon({ type, color }) {
  if (type === "parking") {
    return (
      <View
        style={{
          width: 22,
          height: 22,
          borderRadius: 6,
          borderWidth: 1.8,
          borderColor: color,
          alignItems: "center",
          justifyContent: "center",
        }}
      >
        <Text
          style={{
            fontSize: 12,
            fontWeight: "900",
            color,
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
            backgroundColor: color,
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
          backgroundColor: color,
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
  return (
    <SafeAreaProvider initialMetrics={initialWindowMetrics}>
      <CustomerApp />
    </SafeAreaProvider>
  );
}

function CustomerApp() {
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
  const [showTopup, setShowTopup] = useState(false);
  const [updatingCard, setUpdatingCard] = useState(false);

  const [slotsData, setSlotsData] = useState({ total: 4, empty: 0, slots: [] });
  const [profile, setProfile] = useState(null);
  const [loading, setLoading] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const refreshVersion = useRef(0);
  const sessionVersion = useRef(0);

  const theme = getTheme(darkMode);

  const signOut = useCallback(() => {
    sessionVersion.current += 1;
    refreshVersion.current += 1;
    setPassword("");
    setProfile(null);
    setAuthenticated(false);
    setRefreshing(false);
    setUpdatingCard(false);
    setShowConfig(false);
    setShowTopup(false);
    setTab("parking");
    setErrorMsg("");
  }, []);

  const fetchAll = useCallback(
    async (manual = false) => {
      const version = ++refreshVersion.current;
      if (manual) setRefreshing(true);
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
        if (version !== refreshVersion.current) return;
        if (profRes.status === 401) {
          signOut();
          setErrorMsg("Phiên đăng nhập không hợp lệ. Vui lòng đăng nhập lại.");
          return;
        }
        if (!slotsRes.ok || !profRes.ok) throw new Error("Không tải được dữ liệu");

        const [slots, customer] = await Promise.all([slotsRes.json(), profRes.json()]);
        if (version !== refreshVersion.current) return;
        setSlotsData(slots);
        setProfile(customer);
        setErrorMsg("");
      } catch (e) {
        if (version !== refreshVersion.current) return;
        const reason = e?.name === "AbortError" ? "Quá thời gian chờ" : "Không kết nối được";
        setErrorMsg(`${reason}. Vui lòng kiểm tra kết nối và thử làm mới dữ liệu.`);
      } finally {
        if (version === refreshVersion.current) setRefreshing(false);
      }
    },
    [apiUrl, studentId, password, signOut]
  );

  useEffect(() => {
    if (!authenticated) return undefined;
    fetchAll();
    const id = setInterval(fetchAll, 8000);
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

  const handleTopup = async (details) => {
    const base = apiUrl.replace(/\/+$/, "");
    const session = sessionVersion.current;
    let result;
    try {
      const res = await fetchWithTimeout(`${base}/api/customer/topup/simulate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ student_id: studentId.trim(), password, ...details }),
      });
      if (res.status === 404) {
        const unavailable = new Error("Máy chủ chưa hỗ trợ nạp tiền mô phỏng.");
        unavailable.rejected = true;
        throw unavailable;
      }
      result = await res.json();
      if (res.status >= 400 && res.status < 500) {
        const rejection = new Error(typeof result.detail === "string" ? result.detail : "Kiểm tra thông tin và thử lại.");
        rejection.rejected = true;
        throw rejection;
      }
      if (!res.ok || result.transaction?.topup_request_id !== details.request_id) {
        throw new Error("Thiếu xác nhận giao dịch");
      }
    } catch (error) {
      if (error.rejected) throw error;
      throw new Error("Chưa xác nhận được kết quả. Kiểm tra lại để tiếp tục với cùng mã giao dịch.");
    }

    if (session === sessionVersion.current) {
      setProfile((current) => {
        if (!current?.member) return current;
        const { transaction, balance } = result;
        return {
          ...current,
          member: { ...current.member, balance },
          transactions: [transaction, ...current.transactions.filter((item) => item.id !== transaction.id)]
            .sort((a, b) => b.id - a.id)
            .slice(0, 15),
        };
      });
      fetchAll();
    }
    return result;
  };

  const handleToggleLock = async (locked) => {
    const base = apiUrl.replace(/\/+$/, "");
    const session = sessionVersion.current;
    setUpdatingCard(true);
    try {
      const res = await fetchWithTimeout(`${base}/api/customer/lock-card`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ student_id: studentId.trim(), password, locked }),
      });
      if (!res.ok) throw new Error("Không cập nhật được trạng thái thẻ");
      if (session === sessionVersion.current) {
        setProfile((current) => ({ ...current, member: { ...current.member, is_locked: locked } }));
        fetchAll();
      }
    } catch (e) {
      if (session === sessionVersion.current) Alert.alert("Lỗi", e.message);
    } finally {
      if (session === sessionVersion.current) setUpdatingCard(false);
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
  const slotWidth = screenWidth < 340 ? "100%" : "48.5%";
  const totalSlots = Math.max(Number(slotsData.total || 0), 1);
  const availabilityPct = Math.min(100, Math.round((Number(slotsData.empty || 0) / totalSlots) * 100));
  const isCardLocked = Boolean(member?.is_locked ?? member?.card_locked);

  if (!authenticated) {
    return (
      <SafeAreaView style={[styles.container, { backgroundColor: theme.bg }]}>
        <StatusBar style={darkMode ? "light" : "dark"} />
        <ScrollView
          style={styles.scroll}
          contentContainerStyle={styles.loginScroll}
          automaticallyAdjustKeyboardInsets
          bounces={false}
          overScrollMode="never"
          keyboardDismissMode="on-drag"
          keyboardShouldPersistTaps="handled"
        >
          <View style={styles.loginWrapper}>
            <TouchableOpacity
              accessibilityRole="button"
              accessibilityLabel={darkMode ? "Chuyển sang giao diện sáng" : "Chuyển sang giao diện tối"}
              style={[styles.loginThemeBtn, { backgroundColor: theme.lilacBg, borderColor: theme.lilacBorder }]}
              onPress={() => setDarkMode((v) => !v)}
              activeOpacity={0.8}
            >
              <Text style={[styles.loginThemeBtnText, { color: theme.lilacText }]}>
                {darkMode ? "☀ Sáng" : "☾ Tối"}
              </Text>
            </TouchableOpacity>

            <View style={[styles.loginBrandHeader, { backgroundColor: theme.lilacBg, borderColor: theme.lilacBorder }]}>
              <View style={styles.loginBrandRow}>
                <BrandEmblem size={40} />
                <Text style={[styles.loginBrandTag, { color: theme.lilacText }]}>{APP_NAME}</Text>
                <ParkingCar />
              </View>
              <Text accessibilityRole="header" style={[styles.loginTitle, { color: theme.text }]}>
                {authMode === "login" ? "Chào mừng trở lại" : "Đăng ký thành viên"}
              </Text>
              <Text style={[styles.loginSubtitle, { color: theme.textSecondary }]}>
                {authMode === "login"
                  ? "Quản lý bãi đỗ thông minh, ví điện tử & thẻ RFID"
                  : "Tạo tài khoản mới với đầy đủ thông tin xe & thẻ RFID"}
              </Text>
            </View>

            <View style={[styles.loginCard, { backgroundColor: theme.surface, borderColor: theme.border }]}>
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
                              borderColor: active ? theme.accent : theme.border,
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
                              borderColor: active ? theme.accent : theme.border,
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
                  {showLoginServer ? "▾ Ẩn cấu hình máy chủ" : "▸ Cấu hình máy chủ"}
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
                style={[styles.primaryBtn, { backgroundColor: theme.primaryBtnBg }, loading && { opacity: 0.65 }]}
                onPress={() => (authMode === "login" ? handleLogin() : handleRegister())}
                disabled={loading}
                activeOpacity={0.85}
              >
                {loading ? (
                  <ActivityIndicator color={theme.primaryBtnText} />
                ) : (
                  <Text style={[styles.primaryBtnText, { color: theme.primaryBtnText }]}>
                    {authMode === "login" ? "Đăng nhập" : "Hoàn tất đăng ký"}
                  </Text>
                )}
              </TouchableOpacity>

              {authMode === "login" && (
                <>
                  <TouchableOpacity
                    style={[
                      styles.demoBtn,
                      { backgroundColor: theme.peachBg, borderColor: theme.peachBorder },
                      loading && { opacity: 0.65 },
                    ]}
                    onPress={() => handleLogin("24050094", "123456")}
                    disabled={loading}
                    activeOpacity={0.8}
                  >
                    <Text style={[styles.demoBtnText, { color: theme.peachText }]}>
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
      <View style={{ backgroundColor: theme.surface, borderBottomColor: theme.border, borderBottomWidth: 1 }}>
        <View style={[styles.frame, styles.header]}>
          <View style={styles.brandRow}>
            <BrandEmblem size={38} />
            <Text accessibilityRole="header" style={[styles.title, { color: theme.text }]}>{APP_NAME}</Text>
          </View>
          <TouchableOpacity
            accessibilityRole="button"
            accessibilityState={{ expanded: showConfig }}
            style={[
              styles.configBtn,
              { backgroundColor: theme.lilacBg, borderColor: showConfig ? theme.accent : theme.lilacBorder },
            ]}
            onPress={() => setShowConfig((v) => !v)}
            activeOpacity={0.8}
          >
            <Text style={[styles.configBtnText, { color: theme.lilacText }]}>
              {showConfig ? "Đóng" : "Cài đặt"}
            </Text>
          </TouchableOpacity>
          <View style={styles.memberMetaRow}>
            <Text style={[styles.subtitle, { color: theme.textSecondary }]}>
              {member?.full_name || "Thành viên"}
            </Text>
            {!!member?.registered_plate && (
              <View style={[styles.platePill, { backgroundColor: theme.peachBg, borderColor: theme.peachBorder }]}>
                <Text style={[styles.platePillText, { color: theme.peachText }]}>{member.registered_plate}</Text>
              </View>
            )}
          </View>
        </View>
      </View>

      {showConfig && (
        <View style={[styles.configDrawer, { backgroundColor: theme.surface, borderBottomColor: theme.border }]}>
          <View style={[styles.frame, styles.configContent]}>
            <View style={styles.themeSwitchRow}>
              <Text style={[styles.themeSwitchTitle, { color: theme.text }]}>Giao diện tối</Text>
              <Switch
                accessibilityLabel="Giao diện tối"
                value={darkMode}
                onValueChange={setDarkMode}
                trackColor={{ false: theme.progressTrack, true: theme.accent }}
                thumbColor={darkMode ? theme.primaryBtnText : "#FFFFFF"}
              />
            </View>
            <View style={styles.rowGap}>
              <TouchableOpacity
                accessibilityRole="button"
                style={[styles.primaryBtn, styles.configAction, { backgroundColor: theme.primaryBtnBg }]}
                onPress={() => fetchAll(true)}
                disabled={refreshing}
                activeOpacity={0.85}
              >
                <Text style={[styles.primaryBtnText, { color: theme.primaryBtnText, textAlign: "center" }]}>
                  {refreshing ? "Đang đồng bộ" : "Đồng bộ dữ liệu"}
                </Text>
              </TouchableOpacity>
              <TouchableOpacity
                accessibilityRole="button"
                style={[styles.dangerBtn, styles.configAction, { backgroundColor: theme.crimsonBg, borderColor: theme.crimsonBorder }]}
                onPress={signOut}
                activeOpacity={0.85}
              >
                <Text style={[styles.dangerBtnText, { color: theme.crimsonText }]}>Đăng xuất</Text>
              </TouchableOpacity>
            </View>
          </View>
        </View>
      )}

      {!!errorMsg && (
        <View style={[styles.errorBanner, { backgroundColor: theme.crimsonBg, borderBottomColor: theme.crimsonBorder }]}>
          <Text style={[styles.errorText, { color: theme.crimsonText }]}>{errorMsg}</Text>
        </View>
      )}

      <ScrollView
        key={tab}
        style={styles.scroll}
        contentContainerStyle={[styles.frame, styles.scrollContent]}
        bounces={false}
        overScrollMode="never"
      >
        {/* TAB 1: BÃI XE */}
        {tab === "parking" && (
          <>
            <View style={[styles.parkingHero, { backgroundColor: theme.lilacBg, borderColor: theme.lilacBorder }]}>
              <View pointerEvents="none" style={[styles.heroCircle, { backgroundColor: theme.pinkBg }]} />
              <View style={styles.heroTopRow}>
                <Text accessibilityRole="header" style={[styles.heroTitle, { color: theme.text }]}>Bãi xe hôm nay</Text>
                <TouchableOpacity
                  accessibilityLabel="Làm mới trạng thái bãi xe"
                  accessibilityRole="button"
                  accessibilityState={{ busy: refreshing }}
                  disabled={refreshing}
                  onPress={() => fetchAll(true)}
                  style={[styles.refreshButton, { backgroundColor: theme.surface }]}
                >
                  <Text style={[styles.refreshText, { color: theme.lilacText }]}>{refreshing ? "Đang tải" : "Làm mới"}</Text>
                </TouchableOpacity>
              </View>

              <View style={styles.heroMetricRow}>
                <View style={styles.heroMetric}>
                  <Text style={[styles.heroBigNumber, { color: theme.lilacText }]}>{slotsData.empty}/{slotsData.total}</Text>
                  <Text style={[styles.heroMetricLabel, { color: theme.lilacText }]}>ô còn trống</Text>
                </View>
                <ParkingCar />
              </View>

              <View style={[styles.progressTrack, { backgroundColor: theme.progressTrack }]}>
                <View style={[styles.progressFill, { width: `${availabilityPct}%`, backgroundColor: theme.accent }]} />
              </View>

              <Text style={[styles.heroSubHint, { color: theme.textSecondary }]}>Tự cập nhật mỗi 8 giây</Text>
            </View>

            <View>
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
                        { width: slotWidth, backgroundColor: theme.emeraldBg, borderColor: theme.emeraldBorder },
                      ]}
                    >
                      <View style={styles.slotTopBar}>
                        <View style={[styles.slotBadge, { backgroundColor: theme.surface }]}>
                          <Text style={[styles.slotBadgeText, { color: theme.emeraldText }]}>P</Text>
                        </View>
                        <Text style={[styles.slotReadyText, { color: theme.emeraldText }]}>Sẵn sàng</Text>
                      </View>
                      <Text style={[styles.slotName, { color: theme.text }]}>{slot.slot_name}</Text>
                    </View>
                  ))
                )}
              </View>
            </View>

            <View style={[styles.card, { backgroundColor: theme.peachBg, borderColor: theme.peachBorder }]}>
              <Text style={[styles.sectionTitle, { color: theme.text }]}>Bảng giá dịch vụ</Text>
              <View style={styles.priceRow}>
                <View style={styles.priceInfo}>
                  <Text style={[styles.priceName, { color: theme.text }]}>Ô tô (4–7 chỗ)</Text>
                  <Text style={[styles.muted, { color: theme.textSecondary }]}>Tiêu chuẩn theo giờ</Text>
                </View>
                <View style={[styles.priceBadge, { backgroundColor: theme.surface, borderColor: theme.peachBorder }]}>
                  <Text style={[styles.priceVal, { color: theme.peachText }]}>10.000 đ / giờ</Text>
                </View>
              </View>
              <View style={[styles.divider, { backgroundColor: theme.peachBorder }]} />
              <View style={styles.priceRow}>
                <View style={styles.priceInfo}>
                  <Text style={[styles.priceName, { color: theme.text }]}>Xe tải</Text>
                  <Text style={[styles.muted, { color: theme.textSecondary }]}>Khu vực tải trọng lớn</Text>
                </View>
                <View style={[styles.priceBadge, { backgroundColor: theme.surface, borderColor: theme.peachBorder }]}>
                  <Text style={[styles.priceVal, { color: theme.peachText }]}>15.000 đ / giờ</Text>
                </View>
              </View>
            </View>
          </>
        )}

        {/* TAB 2: VÍ & THẺ */}
        {tab === "wallet" && (
          <>
            <View style={[styles.card, styles.walletSummary, { backgroundColor: theme.lilacBg, borderColor: theme.lilacBorder }]}>
              <View style={styles.walletBalance}>
                <Text style={[styles.walletLabel, { color: theme.lilacText }]}>Số dư ví</Text>
                <Text accessibilityLiveRegion="polite" style={[styles.walletAmount, { color: theme.lilacText }]}>
                  {member ? formatVnd(member.balance) : "—"}
                </Text>
              </View>
              <TouchableOpacity
                accessibilityRole="button"
                accessibilityLabel="Nạp tiền"
                disabled={!member}
                style={[styles.walletAction, { backgroundColor: theme.primaryBtnBg }]}
                onPress={() => setShowTopup(true)}
                activeOpacity={0.85}
              >
                <Text style={[styles.walletActionText, { color: theme.primaryBtnText }]}>＋ Nạp tiền</Text>
              </TouchableOpacity>
            </View>

            <View style={[styles.rfidCard, { backgroundColor: theme.emeraldBg, borderColor: theme.emeraldBorder }]}>
              <View pointerEvents="none" style={[styles.rfidRing, { borderColor: theme.emeraldBorder }]} />

              <View style={styles.rfidTopRow}>
                <RfidChip />
                <Text accessibilityRole="header" style={[styles.rfidTitle, { color: theme.emeraldText }]}>Thẻ gửi xe RFID</Text>
                <View style={[
                  styles.cardStatusPill,
                  { backgroundColor: isCardLocked ? theme.crimsonBg : theme.surface, borderColor: isCardLocked ? theme.crimsonBorder : theme.emeraldBorder },
                ]}>
                  <Text style={[styles.cardStatusText, { color: isCardLocked ? theme.crimsonText : theme.emeraldText }]}>
                    {isCardLocked ? "Đã khóa" : "Hoạt động"}
                  </Text>
                </View>
              </View>

              <View style={styles.rfidIdentity}>
                <Text style={[styles.rfidMetaLabel, { color: theme.emeraldText }]}>Chủ thẻ</Text>
                <Text style={[styles.rfidName, { color: theme.text }]}>{member?.full_name || "—"}</Text>
                <Text style={[styles.rfidMetaLabel, { color: theme.emeraldText }]}>Mã thẻ RFID</Text>
                <Text selectable style={[styles.rfidCode, { color: theme.text }]}>{member?.rfid_uid || "—"}</Text>
              </View>

              <View style={[styles.rfidFooterRow, { borderTopColor: theme.emeraldBorder }]}>
                <View style={styles.rfidMeta}>
                  <Text style={[styles.rfidMetaLabel, { color: theme.emeraldText }]}>Mã thành viên</Text>
                  <Text selectable style={[styles.rfidMetaValue, { color: theme.text }]}>{member?.student_id || "—"}</Text>
                </View>
                <View style={styles.rfidMeta}>
                  <Text style={[styles.rfidMetaLabel, { color: theme.emeraldText }]}>Biển số đăng ký</Text>
                  <Text selectable style={[styles.rfidMetaValue, { color: theme.text }]}>{member?.registered_plate || "—"}</Text>
                </View>
              </View>
            </View>

            <View style={[styles.card, { backgroundColor: theme.peachBg, borderColor: theme.peachBorder }]}>
              <View style={styles.lockRow}>
                <View style={[styles.lockIconBox, { backgroundColor: isCardLocked ? theme.crimsonBg : theme.surface }]}>
                  <Text style={[styles.lockIconText, { color: isCardLocked ? theme.crimsonText : theme.peachText }]}>
                    {isCardLocked ? "✕" : "✓"}
                  </Text>
                </View>
                <View style={{ flex: 1, paddingHorizontal: 12 }}>
                  <Text style={[styles.sectionTitle, { color: theme.text }]}>Khóa thẻ RFID</Text>
                  <Text style={[styles.muted, { color: theme.textSecondary }]}>
                    {isCardLocked ? "Thẻ đang bị chặn tại cổng." : "Khóa khi thất lạc để chặn quẹt thẻ tại cổng."}
                  </Text>
                </View>
                <Switch
                  accessibilityLabel="Khóa thẻ RFID"
                  value={isCardLocked}
                  disabled={updatingCard}
                  onValueChange={handleToggleLock}
                  trackColor={{ false: theme.progressTrack, true: theme.crimsonText }}
                  thumbColor={darkMode ? theme.primaryBtnText : "#FFFFFF"}
                />
              </View>
            </View>
          </>
        )}

        {/* TAB 3: LỊCH SỬ */}
        {tab === "history" && (
          <>
            <View style={[styles.card, { backgroundColor: theme.surface, borderColor: theme.border }]}>
              <View style={[styles.historyHeading, { backgroundColor: theme.peachBg }]}>
                <NavIcon type="history" color={theme.peachText} />
                <Text style={[styles.historyTitle, { color: theme.peachText }]}>Lượt gửi xe gần đây</Text>
                <Text style={[styles.sectionCount, { color: theme.peachText }]}>{sessions.length} lượt</Text>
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
                              { backgroundColor: isDone ? theme.surfaceAlt : theme.emeraldBg },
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
              <View style={[styles.historyHeading, { backgroundColor: theme.lilacBg }]}>
                <NavIcon type="wallet" color={theme.lilacText} />
                <Text style={[styles.historyTitle, { color: theme.lilacText }]}>Lịch sử giao dịch ví</Text>
                <Text style={[styles.sectionCount, { color: theme.lilacText }]}>{transactions.length} giao dịch</Text>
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
                        {!!t.topup_request_id && (
                          <Text selectable style={[styles.muted, { color: theme.textSecondary }]}>
                            {topupReference(t.topup_request_id)}
                          </Text>
                        )}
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

      <TopupFlow
        visible={showTopup}
        theme={theme}
        onClose={() => setShowTopup(false)}
        onSubmit={handleTopup}
        onShowHistory={() => setTab("history")}
      />

      {/* Bottom Tab Bar */}
      <View style={[styles.tabBar, { backgroundColor: theme.surface, borderTopColor: theme.border }]}>
        <View style={[styles.frame, styles.tabRow]} accessibilityRole="tablist">
          {[
            { id: "parking", label: "Bãi xe", tint: theme.lilacBg, color: theme.lilacText },
            { id: "wallet", label: "Ví & Thẻ", tint: theme.emeraldBg, color: theme.emeraldText },
            { id: "history", label: "Lịch sử", tint: theme.peachBg, color: theme.peachText },
          ].map((item) => {
            const active = tab === item.id;
            const color = active ? item.color : theme.textMuted;
            return (
              <TouchableOpacity
                key={item.id}
                accessibilityRole="tab"
                accessibilityState={{ selected: active }}
                style={[
                  styles.tabItem,
                  active && { backgroundColor: item.tint },
                ]}
                onPress={() => setTab(item.id)}
                activeOpacity={0.8}
              >
                <NavIcon type={item.id} color={color} />
                <Text
                  style={[
                    styles.tabText,
                    { color },
                    active && { fontWeight: "800" },
                  ]}
                >
                  {item.label}
                </Text>
              </TouchableOpacity>
            );
          })}
        </View>
      </View>
    </SafeAreaView>
  );
}

const cardShadow = Platform.select({
  ios: {
    shadowColor: "#422B66",
    shadowOffset: { width: 0, height: 4 },
    shadowOpacity: 0.07,
    shadowRadius: 10,
  },
  android: {
    elevation: 2,
  },
  default: {
    boxShadow: "0px 4px 14px rgba(66, 43, 102, 0.07)",
  },
});

const styles = StyleSheet.create({
  container: { flex: 1 },
  frame: { width: "100%", maxWidth: 640, alignSelf: "center" },

  /* Login */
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
    borderWidth: 1,
    paddingHorizontal: 12,
    minHeight: 44,
    justifyContent: "center",
    borderRadius: 20,
    marginBottom: 8,
  },
  loginThemeBtnText: {
    fontSize: 12,
    fontWeight: "700",
  },
  loginBrandHeader: {
    borderWidth: 1,
    borderRadius: 22,
    padding: 16,
    marginBottom: 12,
  },
  loginBrandRow: { flexDirection: "row", alignItems: "center", gap: 8 },
  loginBrandTag: {
    flex: 1,
    minWidth: 0,
    fontSize: 13,
    fontWeight: "800",
  },
  loginTitle: {
    fontSize: 25,
    fontWeight: "800",
    marginTop: 10,
    letterSpacing: -0.3,
  },
  loginSubtitle: {
    fontSize: 13,
    marginTop: 5,
  },
  loginCard: {
    borderWidth: 1,
    borderRadius: 20,
    padding: 16,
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
  primaryBtn: {
    borderRadius: 12,
    paddingVertical: 14,
    paddingHorizontal: 16,
    alignItems: "center",
    justifyContent: "center",
    marginTop: 4,
  },
  primaryBtnText: {
    fontSize: 14.5,
    fontWeight: "800",
    letterSpacing: 0.3,
  },
  demoBtn: {
    borderWidth: 1,
    borderRadius: 12,
    paddingVertical: 13,
    paddingHorizontal: 16,
    alignItems: "center",
    marginTop: 10,
  },
  demoBtnText: {
    fontSize: 13.5,
    fontWeight: "700",
  },
  demoHint: {
    fontSize: 11.5,
    textAlign: "center",
    marginTop: 14,
  },

  header: {
    paddingHorizontal: 16,
    paddingVertical: 10,
    flexDirection: "row",
    flexWrap: "wrap",
    alignItems: "center",
    columnGap: 10,
    rowGap: 7,
  },
  brandRow: {
    flexDirection: "row",
    alignItems: "center",
    flex: 1,
    minWidth: 0,
    gap: 10,
  },
  title: { flex: 1, fontSize: 19, fontWeight: "800", letterSpacing: -0.2 },
  memberMetaRow: {
    width: "100%",
    flexDirection: "row",
    flexWrap: "wrap",
    alignItems: "center",
    gap: 7,
  },
  subtitle: {
    maxWidth: "100%",
    fontSize: 14,
    fontWeight: "700",
  },
  platePill: {
    maxWidth: "100%",
    borderWidth: 1,
    paddingHorizontal: 7,
    paddingVertical: 2,
    borderRadius: 6,
  },
  platePillText: { fontSize: 10.5, fontWeight: "800" },
  configBtn: {
    paddingHorizontal: 11,
    minHeight: 44,
    justifyContent: "center",
    borderRadius: 10,
    borderWidth: 1,
  },
  configBtnText: { fontSize: 12, fontWeight: "700" },

  configDrawer: { borderBottomWidth: 1 },
  configContent: { padding: 16, gap: 10 },
  configAction: { flex: 1, marginTop: 0, alignSelf: "stretch", justifyContent: "center" },
  themeSwitchRow: {
    flexDirection: "row",
    gap: 8,
    alignItems: "center",
    justifyContent: "space-between",
  },
  themeSwitchTitle: { flex: 1, fontSize: 14, fontWeight: "800" },

  scroll: { flex: 1, ...Platform.select({ web: { overscrollBehaviorY: "none" } }) },
  scrollContent: { paddingHorizontal: 16, paddingVertical: 14, gap: 12 },

  /* Cards & Common */
  card: {
    borderWidth: 1,
    borderRadius: 19,
    padding: 14,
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
  dangerBtnText: { fontSize: 14, fontWeight: "800", textAlign: "center" },
  errorBanner: {
    borderBottomWidth: 1,
    paddingVertical: 9,
    paddingHorizontal: 16,
  },
  errorText: { fontSize: 12.5, fontWeight: "600", textAlign: "center" },

  /* Tab 1: Parking */
  parkingHero: {
    borderRadius: 22,
    padding: 14,
    overflow: "hidden",
    borderWidth: 1,
  },
  heroCircle: {
    position: "absolute",
    right: -16,
    bottom: -60,
    width: 170,
    height: 170,
    borderRadius: 85,
  },
  heroTopRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    gap: 6,
    marginBottom: 2,
  },
  heroTitle: {
    flex: 1,
    fontSize: 23,
    fontWeight: "800",
    letterSpacing: -0.6,
  },
  refreshButton: {
    minHeight: 44,
    justifyContent: "center",
    paddingHorizontal: 10,
    borderRadius: 11,
  },
  refreshText: { fontSize: 12, fontWeight: "700" },
  heroMetricRow: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: 8, marginBottom: 10 },
  heroMetric: { flex: 1, flexDirection: "row", flexWrap: "wrap", alignItems: "baseline", columnGap: 7 },
  heroBigNumber: { fontSize: 42, fontWeight: "800", letterSpacing: -1.8, fontVariant: ["tabular-nums"] },
  heroMetricLabel: { fontSize: 13, fontWeight: "700" },
  progressTrack: {
    height: 7,
    borderRadius: 5,
    overflow: "hidden",
    marginBottom: 7,
  },
  progressFill: { height: "100%", borderRadius: 5 },
  heroSubHint: { fontSize: 11.5 },
  carIllustration: { width: 74, height: 48, flexShrink: 0, transform: [{ rotate: "-8deg" }] },
  carWindow: {
    position: "absolute", top: 4, left: 14, width: 43, height: 24, borderWidth: 4,
    borderColor: "#EE8EA7", borderTopLeftRadius: 12, borderTopRightRadius: 16, backgroundColor: "#DBF5FA",
  },
  carBody: {
    position: "absolute", top: 19, left: 3, right: 3, height: 23, borderRadius: 9, borderTopRightRadius: 14,
    borderBottomWidth: 3, borderBottomColor: "#CB6386", backgroundColor: "#EE8EA7",
  },
  carLight: { position: "absolute", top: 25, right: 7, width: 9, height: 6, borderRadius: 4, backgroundColor: "#FFF0BA" },
  carWheel: {
    position: "absolute", bottom: 2, width: 15, height: 15, borderRadius: 8, borderWidth: 3,
    borderColor: "#9282AB", backgroundColor: "#403052",
  },
  carRearWheel: { left: 12 },
  carFrontWheel: { right: 11 },

  sectionHeaderRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 10,
    paddingHorizontal: 2,
  },
  sectionHeading: { fontSize: 15.5, fontWeight: "800" },
  sectionCount: { fontSize: 12, fontWeight: "700" },
  slotGrid: { flexDirection: "row", flexWrap: "wrap", justifyContent: "space-between", rowGap: 10 },
  slotCard: {
    borderWidth: 1,
    borderRadius: 15,
    padding: 11,
  },
  slotTopBar: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    flexWrap: "wrap",
    gap: 4,
    marginBottom: 5,
  },
  slotBadge: {
    width: 26,
    height: 26,
    borderRadius: 8,
    alignItems: "center",
    justifyContent: "center",
  },
  slotBadgeText: { fontSize: 12.5, fontWeight: "800" },
  slotReadyText: { fontSize: 11, fontWeight: "700" },
  slotName: { fontSize: 16, fontWeight: "800", marginBottom: 2 },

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
  priceRow: { flexDirection: "row", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: 6, paddingVertical: 9 },
  priceInfo: { flexGrow: 1, flexShrink: 1 },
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

  /* Wallet and RFID */
  walletSummary: { flexDirection: "row", alignItems: "center", flexWrap: "wrap", gap: 12 },
  walletBalance: { flexGrow: 1, flexShrink: 1 },
  walletLabel: { fontSize: 13, fontWeight: "700" },
  walletAmount: { fontSize: 30, letterSpacing: -0.7, fontWeight: "900", marginTop: 2 },
  walletAction: { minHeight: 44, paddingVertical: 10, paddingHorizontal: 14, borderRadius: 12, justifyContent: "center" },
  walletActionText: { fontSize: 14, fontWeight: "800", textAlign: "center" },
  rfidCard: {
    borderRadius: 22,
    padding: 17,
    overflow: "hidden",
    borderWidth: 1,
  },
  rfidRing: {
    position: "absolute",
    right: -66,
    top: -54,
    width: 184,
    height: 184,
    borderRadius: 92,
    borderWidth: 14,
  },
  rfidTopRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    alignItems: "center",
    gap: 8,
    marginBottom: 12,
  },
  rfidTitle: { fontSize: 14, fontWeight: "800", flexGrow: 1, flexShrink: 1 },
  chipOuter: {
    width: 40,
    height: 28,
    borderRadius: 6,
    backgroundColor: "#F6C9A4",
    borderWidth: 1,
    borderColor: "#B77C5C",
    alignItems: "center",
    justifyContent: "center",
    overflow: "hidden",
  },
  chipLineH: { position: "absolute", width: "100%", height: 1, backgroundColor: "#BA8564" },
  chipLineV: { position: "absolute", height: "100%", width: 1, backgroundColor: "#BA8564" },
  chipCore: {
    width: 14,
    height: 12,
    borderRadius: 3,
    borderWidth: 1,
    borderColor: "#BA8564",
    backgroundColor: "#FFE5CC",
  },
  cardStatusPill: {
    borderWidth: 1,
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 20,
  },
  cardStatusText: { fontSize: 11, fontWeight: "700" },
  rfidIdentity: { marginBottom: 13 },
  rfidName: { fontSize: 22, fontWeight: "800", marginTop: 2, marginBottom: 10 },
  rfidCode: { fontSize: 16, fontWeight: "700", marginTop: 2 },
  rfidFooterRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 10,
    borderTopWidth: 1,
    paddingTop: 12,
  },
  rfidMeta: { flexGrow: 1, flexShrink: 1 },
  rfidMetaLabel: { fontSize: 11.5, fontWeight: "700" },
  rfidMetaValue: { fontSize: 13, fontWeight: "700", marginTop: 2 },

  lockRow: { flexDirection: "row", alignItems: "center" },
  lockIconBox: {
    width: 42,
    height: 42,
    borderRadius: 12,
    alignItems: "center",
    justifyContent: "center",
  },
  lockIconText: { fontSize: 17, fontWeight: "800" },

  /* Tab 3: History */
  historyHeading: {
    flexDirection: "row",
    flexWrap: "wrap",
    alignItems: "center",
    gap: 7,
    padding: 9,
    borderRadius: 12,
    marginBottom: 10,
  },
  historyTitle: { flexGrow: 1, flexShrink: 1, fontSize: 14, fontWeight: "800" },
  listItem: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    paddingVertical: 12,
    borderBottomWidth: 1,
  },
  itemTopRow: { flexDirection: "row", flexWrap: "wrap", alignItems: "center", gap: 6, marginBottom: 3 },
  itemTitle: { fontSize: 13.5, fontWeight: "800" },
  statusTag: { paddingHorizontal: 7, paddingVertical: 2, borderRadius: 6 },
  statusTagText: { fontSize: 10.5, fontWeight: "700" },
  feeText: { fontSize: 13.5, fontWeight: "800" },

  /* Bottom Tab Bar */
  tabBar: { borderTopWidth: 1 },
  tabRow: {
    flexDirection: "row",
    paddingTop: 8,
    paddingBottom: 8,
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
