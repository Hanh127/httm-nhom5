import React, { useRef, useState } from "react";
import { randomUUID } from "expo-crypto";
import { StatusBar } from "expo-status-bar";
import {
  ActivityIndicator,
  Modal,
  Platform,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from "react-native";
import { SafeAreaProvider, SafeAreaView } from "react-native-safe-area-context";

const MIN_AMOUNT = 10000;
const MAX_AMOUNT = 5000000;
const PRESET_AMOUNTS = [50000, 100000, 200000];

const METHODS = [
  {
    id: "bank_transfer",
    name: "Chuyển khoản ngân hàng",
    icon: "NH",
    color: "emeraldText",
    tint: "emeraldBg",
    sourceLabel: "Tài khoản nhận",
    source: "Ngân hàng mô phỏng · Bãi Xe Ngoài Trời",
    action: "Xác nhận chuyển khoản",
  },
  {
    id: "momo",
    name: "Ví MoMo",
    icon: "Mo",
    color: "pinkText",
    tint: "pinkBg",
    sourceLabel: "Ví thanh toán",
    source: "Ví MoMo mẫu",
    action: "Xác nhận bằng MoMo",
  },
  {
    id: "credit_card",
    name: "Thẻ tín dụng",
    icon: "•••",
    color: "lilacText",
    tint: "lilacBg",
    sourceLabel: "Thẻ thanh toán",
    source: "Thẻ mẫu · •••• 4242",
    action: "Xác nhận thanh toán thẻ",
  },
];

export const formatVnd = (value) => `${Number(value || 0).toLocaleString("vi-VN")} đ`;

export const topupReference = (id) => `NAP-${id.slice(-12).toUpperCase()}`;

export default function TopupFlow({ visible, theme, onClose, onSubmit, onShowHistory }) {
  const [stage, setStage] = useState("details");
  const [amountText, setAmountText] = useState(String(PRESET_AMOUNTS[1]));
  const [method, setMethod] = useState(null);
  const [requestId, setRequestId] = useState(null);
  const [receipt, setReceipt] = useState(null);
  const [pending, setPending] = useState(false);
  const [retry, setRetry] = useState(false);
  const [error, setError] = useState("");
  const submitting = useRef(false);

  const amount = Number(amountText);
  const validAmount = Number.isInteger(amount) && amount >= MIN_AMOUNT && amount <= MAX_AMOUNT;

  function close() {
    if (submitting.current) return;
    if (!retry) {
      setStage("details");
      setAmountText(String(PRESET_AMOUNTS[1]));
      setMethod(null);
      setRequestId(null);
      setReceipt(null);
      setError("");
    }
    onClose();
  }

  function setAmount(value) {
    setAmountText(value.replace(/[^0-9]/g, ""));
    setError("");
  }

  function review() {
    if (!validAmount || !method) {
      setError(
        validAmount
          ? "Vui lòng chọn phương thức thanh toán."
          : `Nhập số tiền từ ${formatVnd(MIN_AMOUNT)} đến ${formatVnd(MAX_AMOUNT)}.`,
      );
      return;
    }
    try {
      setRequestId(randomUUID());
      setError("");
      setStage("review");
    } catch {
      setError("Chưa tạo được mã giao dịch. Vui lòng thử lại.");
    }
  }

  async function confirm() {
    if (submitting.current) return;
    submitting.current = true;
    setPending(true);
    setError("");
    try {
      const result = await onSubmit({ amount, payment_method: method.id, request_id: requestId });
      setReceipt(result);
      setRetry(false);
      setStage("receipt");
    } catch (err) {
      setRetry(!err.rejected);
      setError(err.message);
    } finally {
      setPending(false);
      submitting.current = false;
    }
  }

  return (
    <Modal animationType="slide" visible={visible} onRequestClose={close}>
      <SafeAreaProvider>
        <SafeAreaView style={[styles.screen, { backgroundColor: theme.bg }]}>
          <StatusBar style={theme.isDark ? "light" : "dark"} />
          <View style={[styles.header, { backgroundColor: theme.lilacBg, borderBottomColor: theme.lilacBorder }]}>
            <Text accessibilityRole="header" style={[styles.title, { color: theme.text }]}>Nạp tiền vào ví</Text>
            <TouchableOpacity
              accessibilityRole="button"
              style={[styles.closeButton, { backgroundColor: theme.surface }]}
              onPress={close}
              disabled={pending}
            >
              <Text style={[styles.closeText, { color: theme.lilacText }]}>Đóng</Text>
            </TouchableOpacity>
          </View>

          <ScrollView
            key={stage}
            style={styles.scroll}
            contentContainerStyle={styles.scrollContent}
            automaticallyAdjustKeyboardInsets
            bounces={false}
            overScrollMode="never"
            keyboardDismissMode="on-drag"
            keyboardShouldPersistTaps="handled"
          >
            {stage !== "receipt" && (
              <Text style={[styles.note, { backgroundColor: theme.peachBg, color: theme.peachText }]}>
                Thanh toán mô phỏng. Tiền chỉ được cộng vào ví trong ứng dụng.
              </Text>
            )}

            {stage === "details" && (
              <>
                <View style={[styles.panel, { backgroundColor: theme.surface, borderColor: theme.border }]}>
                  <Text style={[styles.heading, { color: theme.text }]}>Số tiền nạp</Text>
                  <View style={[styles.amountField, { backgroundColor: theme.lilacBg, borderColor: theme.lilacBorder }]}>
                    <TextInput
                      accessibilityLabel="Số tiền nạp"
                      inputMode="numeric"
                      maxLength={16}
                      value={amountText ? amount.toLocaleString("vi-VN") : ""}
                      onChangeText={setAmount}
                      placeholder="Nhập số tiền"
                      placeholderTextColor={theme.textMuted}
                      style={[styles.amountInput, { color: theme.lilacText }]}
                    />
                    <Text style={[styles.closeText, { color: theme.lilacText }]}>đ</Text>
                  </View>
                  <View style={styles.presets}>
                    {PRESET_AMOUNTS.map((preset) => {
                      const selected = amount === preset;
                      return (
                        <TouchableOpacity
                          key={preset}
                          accessibilityRole="button"
                          accessibilityState={{ selected }}
                          onPress={() => setAmount(String(preset))}
                          style={[
                            styles.preset,
                            { backgroundColor: selected ? theme.lilacBg : theme.surfaceAlt, borderColor: selected ? theme.accent : theme.border },
                          ]}
                        >
                          <Text style={[styles.presetText, { color: selected ? theme.lilacText : theme.text }]}>{formatVnd(preset)}</Text>
                        </TouchableOpacity>
                      );
                    })}
                  </View>
                  <Text style={[styles.detailLabel, { color: theme.textSecondary }]}>
                    Từ {formatVnd(MIN_AMOUNT)} đến {formatVnd(MAX_AMOUNT)}
                  </Text>
                </View>

                <View style={[styles.panel, { backgroundColor: theme.surface, borderColor: theme.border }]}>
                  <Text style={[styles.heading, { color: theme.text }]}>Phương thức thanh toán</Text>
                  {METHODS.map((option) => {
                    const selected = option.id === method?.id;
                    return (
                      <TouchableOpacity
                        key={option.id}
                        accessibilityRole="radio"
                        accessibilityLabel={option.name}
                        accessibilityState={{ checked: selected }}
                        onPress={() => {
                          setMethod(option);
                          setError("");
                        }}
                        style={[
                          styles.method,
                          { borderColor: selected ? theme.accent : theme.border, backgroundColor: selected ? theme.lilacBg : theme.surface },
                        ]}
                      >
                        <View style={[styles.methodIcon, { backgroundColor: theme[option.tint] }]}>
                          <Text style={[styles.closeText, { color: theme[option.color] }]}>{option.icon}</Text>
                        </View>
                        <Text style={[styles.methodName, { color: theme.text }]}>{option.name}</Text>
                        <View style={[styles.radio, { borderColor: selected ? theme.accent : theme.textMuted }]}>
                          {selected && <View style={[styles.radioDot, { backgroundColor: theme.accent }]} />}
                        </View>
                      </TouchableOpacity>
                    );
                  })}
                </View>
              </>
            )}

            {stage === "review" && (
              <View style={[styles.panel, { backgroundColor: theme.surface, borderColor: theme.border }]}>
                <Text style={[styles.heading, styles.reviewHeading, { color: theme.lilacText, backgroundColor: theme.lilacBg }]}>Kiểm tra giao dịch</Text>
                <Detail label="Số tiền nạp" value={formatVnd(amount)} theme={theme} />
                <Detail label="Phương thức" value={method.name} theme={theme} />
                <Detail label={method.sourceLabel} value={method.source} theme={theme} />
                {method.id === "bank_transfer" && (
                  <Detail label="Nội dung chuyển khoản mẫu" value={topupReference(requestId)} theme={theme} />
                )}
                <Detail label="Phí giao dịch" value={formatVnd(0)} theme={theme} />
              </View>
            )}

            {stage === "receipt" && (
              <View style={[styles.panel, { backgroundColor: theme.surface, borderColor: theme.border }]}>
                <View style={[styles.receiptBanner, { backgroundColor: theme.emeraldBg }]}>
                  <View style={[styles.receiptIcon, { backgroundColor: theme.surface }]}>
                    <Text style={[styles.receiptTick, { color: theme.emeraldText }]}>✓</Text>
                  </View>
                  <Text accessibilityRole="header" style={[styles.receiptTitle, { color: theme.emeraldText }]}>Nạp tiền thành công</Text>
                  <Text style={[styles.receiptAmount, { color: theme.emeraldText }]}>+{formatVnd(receipt.transaction.amount)}</Text>
                </View>
                <Detail label="Số dư ví" value={formatVnd(receipt.balance)} theme={theme} />
                <Detail label="Phương thức" value={method.name} theme={theme} />
                <Detail label="Mã giao dịch" value={topupReference(receipt.transaction.topup_request_id)} theme={theme} />
              </View>
            )}

            {!!error && (
              <Text accessibilityLiveRegion="polite" style={[styles.note, { backgroundColor: theme.crimsonBg, color: theme.crimsonText }]}>
                {error}
              </Text>
            )}

            <TouchableOpacity
              accessibilityRole="button"
              accessibilityState={{ busy: pending, disabled: pending }}
              disabled={pending}
              onPress={stage === "details" ? review : stage === "review" ? confirm : close}
              style={[styles.primaryButton, { backgroundColor: theme.primaryBtnBg }, pending && styles.pending]}
            >
              {pending && <ActivityIndicator color={theme.primaryBtnText} />}
              <Text style={[styles.buttonText, { color: theme.primaryBtnText }]}>
                {stage === "details" && "Tiếp tục"}
                {stage === "review" && (pending ? "Đang xác nhận" : retry ? "Kiểm tra lại giao dịch" : method.action)}
                {stage === "receipt" && "Về Ví & Thẻ"}
              </Text>
            </TouchableOpacity>
            {stage === "review" && !retry && !pending && (
              <TouchableOpacity accessibilityRole="button" style={styles.secondaryButton} onPress={() => {
                setError("");
                setStage("details");
              }}>
                <Text style={[styles.buttonText, { color: theme.lilacText }]}>Chỉnh sửa giao dịch</Text>
              </TouchableOpacity>
            )}
            {stage === "receipt" && (
              <TouchableOpacity accessibilityRole="button" style={styles.secondaryButton} onPress={() => {
                close();
                onShowHistory();
              }}>
                <Text style={[styles.buttonText, { color: theme.lilacText }]}>Xem lịch sử giao dịch</Text>
              </TouchableOpacity>
            )}
          </ScrollView>
        </SafeAreaView>
      </SafeAreaProvider>
    </Modal>
  );
}

function Detail({ label, value, theme }) {
  return (
    <View style={[styles.detail, { borderTopColor: theme.border }]}>
      <Text style={[styles.detailLabel, { color: theme.textSecondary }]}>{label}</Text>
      <Text selectable style={[styles.detailValue, { color: theme.text }]}>{value}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1 },
  header: { flexDirection: "row", alignItems: "center", gap: 12, paddingHorizontal: 16, paddingVertical: 8, borderBottomWidth: 1 },
  title: { flex: 1, fontSize: 19, fontWeight: "800" },
  closeButton: { minHeight: 44, justifyContent: "center", paddingHorizontal: 10, borderRadius: 12 },
  closeText: { fontSize: 14, fontWeight: "700" },
  scroll: { flex: 1, ...Platform.select({ web: { overscrollBehaviorY: "none" } }) },
  scrollContent: { width: "100%", maxWidth: 560, alignSelf: "center", padding: 16, gap: 12 },
  note: { borderRadius: 12, padding: 12, fontSize: 13, lineHeight: 19 },
  panel: { borderWidth: 1, borderRadius: 19, padding: 14, gap: 9 },
  heading: { fontSize: 16, fontWeight: "800" },
  reviewHeading: { borderRadius: 12, padding: 10 },
  amountField: { flexDirection: "row", alignItems: "center", gap: 8, borderWidth: 1, borderRadius: 13, paddingHorizontal: 12 },
  amountInput: { flex: 1, minWidth: 0, minHeight: 48, fontSize: 22, fontWeight: "800" },
  presets: { flexDirection: "row", flexWrap: "wrap", gap: 6 },
  preset: { flexGrow: 1, minHeight: 44, justifyContent: "center", borderWidth: 1, borderRadius: 11, paddingHorizontal: 6, paddingVertical: 6 },
  presetText: { fontSize: 12, fontWeight: "700", textAlign: "center" },
  method: { flexDirection: "row", alignItems: "center", gap: 9, borderWidth: 1, borderRadius: 12, padding: 9 },
  methodIcon: { width: 35, height: 35, borderRadius: 11, alignItems: "center", justifyContent: "center" },
  methodName: { flex: 1, fontSize: 14, fontWeight: "700" },
  radio: { width: 19, height: 19, borderWidth: 1.5, borderRadius: 10, alignItems: "center", justifyContent: "center" },
  radioDot: { width: 9, height: 9, borderRadius: 5 },
  detail: { borderTopWidth: 1, paddingTop: 9, gap: 3 },
  detailLabel: { fontSize: 12, fontWeight: "600" },
  detailValue: { fontSize: 15, fontWeight: "700" },
  receiptBanner: { borderRadius: 14, alignItems: "center", gap: 6, padding: 12 },
  receiptIcon: { width: 42, height: 42, borderRadius: 15, alignItems: "center", justifyContent: "center" },
  receiptTick: { fontSize: 24, fontWeight: "800" },
  receiptTitle: { fontSize: 18, textAlign: "center", fontWeight: "800" },
  receiptAmount: { fontSize: 28, textAlign: "center", fontWeight: "800" },
  primaryButton: { flexDirection: "row", justifyContent: "center", alignItems: "center", gap: 9, minHeight: 48, padding: 12, borderRadius: 12 },
  secondaryButton: { minHeight: 44, justifyContent: "center", alignItems: "center", padding: 8 },
  buttonText: { fontSize: 14, fontWeight: "800", textAlign: "center", flexShrink: 1 },
  pending: { opacity: 0.65 },
});
