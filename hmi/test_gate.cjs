const fs = require("node:fs");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const {test} = require("node:test");
const code = fs.readFileSync(__dirname + "/hmi_servo.html","utf8").split("<script>")[1].split("</script>")[0];
new vm.Script(code);
const section = (from, to) => {
  const start = code.indexOf(from);
  const end = code.indexOf(to, start);
  assert.ok(start >= 0 && end > start);
  return code.slice(start, end);
};
for (const scenario of ["entry", "exit", "cancel", "left", "reject", "retry", "offline"]) {
  test(scenario, async () => {
    const entry = scenario === "entry";
    const gate = entry ? "VAO" : "RA";
    const action = entry ? "entry" : "exit";
    const outcomes = [], sent = [];
    const context = vm.createContext({
      isConnected:true, settingPlateCameraGate:false, plateCameraGate:gate,
      aiCamOpen:[false,scenario !== "offline"], browserStreams:[],
      document:{getElementById:()=>({})}, window:{location:{protocol:"http:"}, confirm:()=>scenario !== "cancel"},
      performance, TextEncoder, setTimeout, clearTimeout, appendLog(){}, showToast(){},
      writer:{async write(bytes){
        const cmd = JSON.parse(Buffer.from(bytes).toString());
        if (!cmd.cmd.endsWith("_open")) return;
        sent.push(cmd);
        if (scenario === "retry" && sent.length === 1) return;
        context.applyServerData({event:cmd.cmd+"_result", token:cmd.token, accepted:scenario !== "reject"});
      }},
      async fetch(url, opts){
        if (url.endsWith("-outcome")) {
          outcomes.push([url, JSON.parse(opts.body).accepted]);
          return {ok:true};
        }
        if (scenario === "left") vm.runInContext("exitPresent=false",context);
        return {ok:true, json:async()=>({ok:true, gate, action, plate:"61A12345", rfid_uid:"ABC",
          entry_token:"in", exit_token:"out", entry_visit:1, entry_scan:1,
          payment_method:"cash",fee:10000})};
      }
    });
    vm.runInContext(section("function applyServerData", "function renderLightUI") +
      section("let nfcScanPending", "function onSliderInput") +
      "entryPresent=exitPresent=true; entryVisit=exitVisit=1;",context);
    await context.handleNfcCardScan({uid:"ABC",entryPresent:entry,exitPresent:!entry,
      entryVisit:1,exitVisit:1,entryScan:1,exitScan:1});
    assert.equal(sent.length, ["cancel","left","offline"].includes(scenario) ? 0 : scenario==="retry" ? 2 : 1);
    for (const cmd of sent) assert.equal(cmd.token,entry?"in":"out");
    assert.deepEqual(outcomes,scenario==="offline" ? [] :
      [["/api/hmi/"+action+"-outcome", !["cancel","left","reject"].includes(scenario)]]);
  });
}

test("Camera and ultrasonic state reaches MySQL endpoint", async () => {
  let body;
  const context = vm.createContext({
    location:{protocol:"http:"}, document:{getElementById:()=>({})}, AbortSignal,
    lcdState:{sensorAuto:true, distances:[-1,8,20,25]}, isConnected:false,
    renderSlotToggles(){}, renderLcdPreview(){}, appendLog(){},
    async fetch(url,opts){assert.equal(url,"/api/hmi/slots");body=JSON.parse(opts.body);return {ok:true};}
  });
  vm.runInContext(section("let lastOverviewSlotsKey", "let roiCalibActive"),context);
  await context.updateOverviewResultUI({slots:[2,0,1,0]});
  assert.deepEqual(body.slots.map(s=>s.status),["misaligned","occupied","misaligned","empty"]);
});
