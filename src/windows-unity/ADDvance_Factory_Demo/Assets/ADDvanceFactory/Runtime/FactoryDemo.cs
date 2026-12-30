using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace ADDvance
{
    public sealed partial class FactoryDemo : MonoBehaviour
    {
        public Transform productTemplate6;
        public Material[] fuseMaterials;
        public Transform productTemplate,scanBar,vlmScanBar,pusher,beacon;
        public Camera presentationCamera,inspectionCamera,vlmCamera;
        public Renderer resultLamp,vlmLamp;
        public Material passMaterial,failMaterial,recheckMaterial,idleMaterial;
        public Transform[] beltMarkers;
        public TextMesh controlDisplay;
        public FactoryFlow Flow {get;private set;}
        public bool Running=>Flow!=null&&Flow.Running;
        public int Inspected=>Flow.Inspected;
        public int Failed=>Flow.Failed;
        public int Rechecked=>Flow.Rechecked;
        public int Rescued=>Flow.Rescued;
        public int SortedPass=>Flow.SortedPass;
        public int SortedFail=>Flow.SortedFail;
        public int Sequence=>Flow.Sequence;
        public float Clock=>Flow.Clock;
        public string Stage=>Flow.Occupant(false)!=null?"CAPTURE":"CONTINUOUS FLOW";
        public bool UseVlm=true;
        public float speed=2.6f,feedInterval=1.8f;
        public int maxProducts=24;
        public bool performanceMode=false,followProduct,expandFeed;
        public int selectedProductId;
        readonly Dictionary<int,Transform> visuals=new Dictionary<int,Transform>();
        readonly Stack<Transform> pool4=new Stack<Transform>(),pool6=new Stack<Transform>();
        Stack<Transform> Pool(Transform t)=>t.Find("Fuse_5")?pool6:pool4;
        static readonly int[][] Profiles={new[]{0,1,0,1,2,3},new[]{1,0,3,1,4,0},new[]{3,1,4,0,1,2}}; // illustrative only
        readonly List<int> released=new List<int>();
        readonly Queue<string> history=new Queue<string>();
        readonly Vector3[] eyes={FactoryPlantExpansion.LineEye,FactoryPlantExpansion.MapEye,new Vector3(3,4.6f,-5),new Vector3(19,4.6f,3),new Vector3(32,8,-11),new Vector3(-23.5f,3.5f,6)};
        readonly Vector3[] targets={FactoryPlantExpansion.LineTarget,FactoryPlantExpansion.MapTarget,new Vector3(0,1.6f,0),new Vector3(16,1.6f,8),new Vector3(28,1,-2),new Vector3(-26,3,17)};
        const int TourView = 6;
        const int BodyShopView = 7;
        static readonly Vector3 BodyShopEye = new Vector3(16, 14, -39);
        static readonly Vector3 BodyShopTarget = new Vector3(4, 1, -17);
        int view;float tourTime,beltPhase,feedTime;
        RenderTexture feed,vlmFeed;
        RenderPipelineAsset previousPipeline;
        UniversalRenderPipelineAsset visualPipeline;
        GUIStyle title,body,small,number,button;
        Texture2D pixel,controlSurface;
        readonly Color cyan=new Color(.3f,.8f,1),green=new Color(.28f,.95f,.66f),amber=new Color(1,.73f,.25f);
        static readonly string[] ViewNames={"LINE VIEW","TOP VIEW","EDGE","VLM","SORTING","WAREHOUSE","AUTO TOUR"};
        void Awake()
        {
            Flow=new FactoryFlow();Flow.Decision+=OnDecision;
            if(!productTemplate6||fuseMaterials==null||fuseMaterials.Length!=5)FactoryGeometry.BuildMixedProducts(this);
            foreach(var marker in beltMarkers)if(marker)marker.gameObject.SetActive(false);
            foreach(var camera in new[]{presentationCamera,inspectionCamera,vlmCamera})if(camera){camera.allowMSAA=true;camera.GetUniversalAdditionalCameraData().antialiasing=AntialiasingMode.SubpixelMorphologicalAntiAliasing;}
            presentationCamera.nearClipPlane=.25f;presentationCamera.farClipPlane=150;
            feed=new RenderTexture(1024,768,24){name="Edge simulated camera"};
            vlmFeed=new RenderTexture(1024,768,24){name="VLM simulated camera"};
            inspectionCamera.targetTexture=feed;vlmCamera.targetTexture=vlmFeed;
            inspectionCamera.enabled=vlmCamera.enabled=false;
            FactoryPlantExpansion.Attach(transform);
            presentationCamera.farClipPlane = 260;
            presentationCamera.transform.SetPositionAndRotation(
                FactoryPlantExpansion.LineEye,
                Quaternion.LookRotation(FactoryPlantExpansion.LineTarget - FactoryPlantExpansion.LineEye));
            ResetLine();SetQuality(performanceMode);
            OpenVehicleSorting();
        }
        void OnDestroy()
        {
            ReleaseLiveInspection();
            ReleaseSequenceCamera();
            if(visualPipeline){QualitySettings.renderPipeline=previousPipeline;Destroy(visualPipeline);}
            if(inspectionCamera)inspectionCamera.targetTexture=null;if(vlmCamera)vlmCamera.targetTexture=null;
            if(feed){feed.Release();Destroy(feed);}if(vlmFeed){vlmFeed.Release();Destroy(vlmFeed);}
            if(pixel)Destroy(pixel);if(controlSurface)Destroy(controlSurface);
        }
        public void StartLine(){Flow.Running=true;}
        public void PauseLine(){Flow.Running=false;}
        public void SetView(int index){view=Mathf.Clamp(index,0,FactoryVehicleFit.View);tourTime=0;}
        public void SetQuality(bool performance)
        {
            performanceMode=performance;QualitySettings.anisotropicFiltering=AnisotropicFiltering.ForceEnable;QualitySettings.shadowDistance=performance?32:85;
            if(!visualPipeline&&GraphicsSettings.currentRenderPipeline is UniversalRenderPipelineAsset source)
            {
                previousPipeline=QualitySettings.renderPipeline;visualPipeline=Instantiate(source);visualPipeline.name="ADDvance scene quality";QualitySettings.renderPipeline=visualPipeline;
            }
            if(visualPipeline){visualPipeline.shadowDistance=performance?25:55;visualPipeline.renderScale=performance?1:1.15f;}
            QualitySettings.shadows=performance?UnityEngine.ShadowQuality.Disable:UnityEngine.ShadowQuality.All;
            presentationCamera.GetUniversalAdditionalCameraData().renderPostProcessing=!performance;
            foreach(var light in GetComponentsInChildren<Light>())
                if(light.type!=LightType.Directional)light.enabled=!performance;
                else {light.shadows=performance?LightShadows.None:LightShadows.Soft;light.shadowBias=.15f;light.shadowNormalBias=.5f;}
            foreach(var probe in GetComponentsInChildren<ReflectionProbe>())probe.enabled=false;
        }
        public void ResetLine()
        {
            Flow.Reset();Flow.FeedLimit=0;history.Clear();
            foreach(var t in visuals.Values){t.gameObject.SetActive(false);Pool(t).Push(t);}visuals.Clear();
            scanBar.gameObject.SetActive(false);vlmScanBar.gameObject.SetActive(false);
            pusher.localPosition=new Vector3(26,1.48f,1.18f);beltPhase=0;
            resultLamp.sharedMaterial=vlmLamp.sharedMaterial=idleMaterial;
        }
        void OnDecision(FactoryFlow.Unit u)
        {
            history.Enqueue("JB-"+u.Id.ToString("D4")+" "+u.SlotCount+"S-"+(char)('A'+u.Profile)+" E:"+u.Edge+"  V:"+u.Vlm+" > "+(u.FinalFail?"FAIL":"PASS"));
            while(history.Count>5)history.Dequeue();
        }
        public void AdvanceSimulation(float dt)
        {
            Flow.UseVlm=UseVlm;Flow.Speed=speed;Flow.FeedInterval=feedInterval;Flow.MaxActive=Mathf.Clamp(maxProducts,2,64);
            Flow.Advance(dt);SyncVisuals();
            if(Running){beltPhase=Mathf.Repeat(beltPhase+speed*dt,.7f);for(int i=0;i<beltMarkers.Length;i++)beltMarkers[i].localPosition=new Vector3(-24+i*.7f+beltPhase,1.295f,0);}
        }
        void SyncVisuals()
        {
            released.Clear();foreach(var pair in visuals){bool found=false;foreach(var u in Flow.Units)if(u.Id==pair.Key){found=true;break;}if(!found)released.Add(pair.Key);}
            foreach(int id in released){var t=visuals[id];t.gameObject.SetActive(false);Pool(t).Push(t);visuals.Remove(id);}
            foreach(var u in Flow.Units)
            {
                if(!visuals.TryGetValue(u.Id,out var t))
                {
                    var pool=u.SlotCount==4?pool4:pool6;
                    t=pool.Count>0?pool.Pop():Instantiate(u.SlotCount==4?productTemplate:productTemplate6,transform);visuals.Add(u.Id,t);
                    t.name="JB-"+u.Id.ToString("D4")+"-"+u.SlotCount+"S-"+(char)('A'+u.Profile);
                    for(int i=0;i<u.SlotCount;i++)
                    {
                        var fuse=t.Find("Fuse_"+i);int color=Profiles[u.Profile][i];bool fault=i==u.FaultSlot;
                        if(fault&&u.FaultKind==2)color=(color+1)%fuseMaterials.Length;
                        fuse.Find("Fuse body").GetComponent<Renderer>().sharedMaterial=fuseMaterials[color];
                        var pos=fuse.localPosition;pos.y=fault&&u.FaultKind==3?.39f:.31f;fuse.localPosition=pos;
                        fuse.gameObject.SetActive(!(fault&&u.FaultKind==1));
                    }
                    t.gameObject.SetActive(true);
                }
                t.localPosition=new Vector3(u.X,1.34f,u.Z);
            }
            AnimateStation(false,scanBar,resultLamp);AnimateStation(true,vlmScanBar,vlmLamp);
            var sorter=Flow.Sorter.Owner;
            float push=sorter!=null&&sorter.FinalFail?Mathf.Sin(sorter.Progress*Mathf.PI):0;
            pusher.localPosition=new Vector3(26,1.48f,1.18f-push*1.8f);
        }
        void AnimateStation(bool vlm,Transform bar,Renderer lamp)
        {
            var u=Flow.Occupant(vlm);bool scanning=u!=null&&!(vlm?u.Reviewed:u.EdgeDone);
            bar.gameObject.SetActive(scanning);if(scanning)bar.localPosition=new Vector3((vlm?16:0)+Mathf.PingPong(u.Timer*1.3f,1.1f)-.55f,1.85f,vlm?8:0);
            lamp.sharedMaterial=scanning?(vlm?recheckMaterial:idleMaterial):u!=null&&u.Decided?(u.FinalFail?failMaterial:passMaterial):idleMaterial;
        }
        void Update()
        {
            UpdateLiveInspection();
            if (showMicResult && Time.unscaledTime >= nextMicRead) ReadMicResult();
            if (sequenceActive)
            {
                UpdateSequence();
                return;
            }
            if(Running)AdvanceSimulation(Time.deltaTime);
            presentationCamera.pixelRect = FactoryPlantExpansion.ToGameViewport(FactoryPlantExpansion.DashboardCamera);
            if(Running)tourTime+=Time.deltaTime;
            int index=view==TourView?(int)(tourTime/8)%eyes.Length:view;
            Vector3 eye = index == FactoryVehicleFit.View && vehicleFit ? FactoryVehicleFit.Eye + vehicleFit.CameraOffset +
                (vehicleFit.ShowingRoute ? new Vector3(1.8f, 2.8f, -1.1f) : Vector3.zero) :
                index == FactoryPlantExpansion.DocksView ? FactoryPlantExpansion.DocksEye :
                index == FactoryPlantExpansion.SiteView ? FactoryPlantExpansion.SiteEye :
                index == BodyShopView ? BodyShopEye : eyes[index];
            Vector3 target = index == FactoryVehicleFit.View && vehicleFit ? FactoryVehicleFit.Target + vehicleFit.CameraOffset :
                index == FactoryPlantExpansion.DocksView ? FactoryPlantExpansion.DocksTarget :
                index == FactoryPlantExpansion.SiteView ? FactoryPlantExpansion.SiteTarget :
                index == BodyShopView ? BodyShopTarget : targets[index];
            if(followProduct&&Flow.Units.Count>0)
            {
                var u=Flow.Units[0];foreach(var candidate in Flow.Units)if(candidate.Id==selectedProductId){u=candidate;break;}
                target=new Vector3(u.X,1.6f,u.Z);eye=target+new Vector3(4,4,-6);
            }
            float blend=1-Mathf.Exp(-Time.unscaledDeltaTime*4);
            presentationCamera.transform.position=Vector3.Lerp(presentationCamera.transform.position,eye,blend);
            presentationCamera.transform.rotation=Quaternion.Slerp(presentationCamera.transform.rotation,Quaternion.LookRotation(target-presentationCamera.transform.position,index==1&&!followProduct?Vector3.forward:Vector3.up),blend);
            feedTime+=Time.unscaledDeltaTime;if(feedTime>(performanceMode?.2f:.08f))
            {
                feedTime=0;inspectionCamera.Render();vlmCamera.Render();
                if(controlDisplay)controlDisplay.text="SIM / NO LIVE AI\nFED "+Sequence+"  ACTIVE "+Flow.Units.Count+"\nEDGE "+Flow.EdgeCompleted+"  VLM "+Rechecked+"\nPASS "+SortedPass+" / FAIL "+SortedFail;
            }
        }
        void Styles()
        {
            if(title!=null)return;
            pixel=new Texture2D(1,1); pixel.SetPixel(0,0,Color.white); pixel.Apply();
            controlSurface=new Texture2D(1,1);controlSurface.SetPixel(0,0,new Color(.16f,.2f,.24f));controlSurface.Apply();
            title=new GUIStyle(GUI.skin.label){fontSize=24,fontStyle=FontStyle.Bold}; title.normal.textColor=Color.white;
            body=new GUIStyle(GUI.skin.label){fontSize=15}; body.normal.textColor=new Color(.8f,.86f,.9f);
            small=new GUIStyle(body){fontSize=12};
            number=new GUIStyle(title){fontSize=29};
            button=new GUIStyle(GUI.skin.button){fontSize=14,fontStyle=FontStyle.Bold};
            button.normal.textColor=Color.white;
            button.normal.background=controlSurface;button.hover.background=controlSurface;button.active.background=controlSurface;
            button.border=new RectOffset(0,0,0,0);
        }
        void Panel(Rect rect,Color color) {GUI.color=color; GUI.DrawTexture(rect,pixel); GUI.color=Color.white;}
        void Label(float x,float y,float w,string value,GUIStyle style) {GUI.Label(new Rect(x,y,w,40),value,style);}
        void Metric(float x, string caption, string value, Color accent)
        {
            var background = new Color(.075f, .108f, .145f);
            Panel(new Rect(x, 61, 211, 39), background);
            Panel(new Rect(x, 61, 3, 39), accent);
            Label(x + 11, 65, 104, caption, small);
            Label(x + 107, 65, 100, value, body);
        }

        void OnGUI()
        {
            if (Flow == null) return;
            Styles();
            var old = GUI.matrix;
            float width = sequenceActive ? 1440 : FactoryPlantExpansion.DashboardWidth;
            float height = FactoryPlantExpansion.DashboardHeight;
            float scale = Mathf.Min(Screen.width / width, Screen.height / height);
            GUI.matrix = Matrix4x4.TRS(
                new Vector3((Screen.width - width * scale) / 2, (Screen.height - height * scale) / 2, 0),
                Quaternion.identity, Vector3.one * scale);
            if (sequenceActive) DrawSequence();
            else DrawPlantDashboard();
            GUI.matrix = old;
        }

        FactoryVehicleFit vehicleFit;
        bool VehicleSortingOpen => view == FactoryVehicleFit.View && vehicleFit;

        void OpenVehicleSorting()
        {
            if (!vehicleFit) vehicleFit = FactoryVehicleFit.Create(transform);
            followProduct = expandFeed = false;
            PauseLine();
            SetView(FactoryVehicleFit.View);
        }

        void DrawPlantDashboard()
        {
            var ink = new Color(.035f, .052f, .072f);
            var panel = new Color(.056f, .082f, .11f);
            var border = new Color(.13f, .23f, .29f);
            Panel(new Rect(0, 0, 1600, 110), ink);
            Panel(new Rect(0, 110, 18, 670), ink);
            Panel(new Rect(1242, 110, 358, 670), ink);
            Panel(new Rect(0, 780, 1600, 120), ink);
            Panel(new Rect(18, 20, 4, 23), cyan);
            Label(30, 17, 780, VehicleSortingOpen
                ? "ADDvance  /  IN-VEHICLE INSPECTION & SORTING"
                : "ADDvance  /  JUNCTION BOX  |  EOL 02", title);
            if (GUI.Button(new Rect(803, 17, 160, 30), showMicResult ? "SHOW CAMERA" : "MIC RESULT FILE", button))
            {
                showMicResult = !showMicResult;
                expandFeed = false;
                if (showMicResult) ReadMicResult();
            }
            if (GUI.Button(new Rect(973, 17, 269, 30), "VEHICLE INSPECTION / SORTING", button))
                OpenVehicleSorting();
            if (LiveModeAvailable)
            {
                bool modeButtonEnabled = GUI.enabled;
                GUI.enabled = modeButtonEnabled && liveProcess == null;
                if (GUI.Button(new Rect(1257, 17, 326, 30),
                    liveMode ? "LIVE MIC / SWITCH TO SIM" : "SIMULATION / SWITCH TO LIVE MIC", button))
                    ToggleLiveMode();
                GUI.enabled = modeButtonEnabled;
            }
            else Label(1257, 20, 326, "SIMULATION  /  NO LIVE AI", body);
            if (VehicleSortingOpen)
            {
                Metric(18, "OK EXIT", vehicleFit.VehiclesOk.ToString(), green);
                Metric(239, "NG REWORK", vehicleFit.VehiclesNg.ToString(), amber);
                Panel(new Rect(460, 61, 782, 39), panel);
                Label(473, 67, 754, vehicleFit.RouteMessage, body);
            }
            else
            {
            Metric(18, "FED / ACTIVE", Sequence + " / " + Flow.Units.Count, cyan);
            Metric(239, "EDGE / FINAL", Flow.EdgeCompleted + " / " + Inspected, cyan);
            Metric(460, "VLM RECHECK", Rechecked.ToString(), amber);
            Metric(681, "OK / NG BINS", SortedPass + " / " + SortedFail, green);
            Panel(new Rect(906, 61, 336, 39), panel);
            Label(917, 68, 317, "4S  " + Flow.Fed4 + " fed     /     6S  " + Flow.Fed6 + " fed", body);
            }
            Label(1257, 69, 300, "PLANT FOOTPRINT   124 x 85 m", small);

            bool useVlmFeed = view == 3 || view == TourView && (int)(tourTime / 8) % eyes.Length == 3;
            var current = Flow.Occupant(useVlmFeed);
            Panel(new Rect(1256, 110, 326, 670), panel);
            Panel(new Rect(1256, 110, 326, 2), border);
            if (showMicResult) DrawMicResultPanel(border);
            else if (view == FactoryVehicleFit.View && vehicleFit) DrawVehicleFitPanel(border);
            else DrawInspectionPanel(useVlmFeed, current, ink, border);

            DrawPlantControls();

            if (expandFeed)
            {
                Panel(new Rect(196, 161, 873, 590), ink);
                GUI.DrawTexture(new Rect(213, 178, 839, 553), useVlmFeed ? vlmFeed : feed, ScaleMode.ScaleToFit, false);
            }
        }

        void DrawInspectionPanel(bool useVlmFeed, FactoryFlow.Unit current, Color ink, Color border)
        {
            Label(1270, 125, 300, (useVlmFeed ? "VLM" : "EDGE") + " CAMERA     /     " +
                (current == null ? "STANDBY" : UnitCaption(current)), body);
            Panel(new Rect(1268, 157, 302, 211), ink);
            GUI.DrawTexture(new Rect(1268, 157, 302, 211), useVlmFeed ? vlmFeed : feed, ScaleMode.ScaleToFit, false);
            Label(1270, 386, 300, "EDGE  /  " + (Flow.Occupant(false)?.State ?? "IDLE") + "    Q " + Flow.QueueAt(false), small);
            Label(1270, 413, 300, "VLM    /  " + (Flow.Occupant(true)?.State ?? "IDLE") + "    Q " + Flow.QueueAt(true), small);
            Label(1270, 440, 300, "LINE RATE  " + (Clock > 0 ? 60 * (SortedPass + SortedFail) / Clock : 0).ToString("F1") + " units/min (sim)", small);
            Panel(new Rect(1268, 478, 302, 1), border);
            Label(1270, 493, 302, "RECENT DECISIONS", body);
            int y = 531;
            foreach (var item in history)
            {
                Label(1270, y, 300, item, small);
                y += 33;
            }
            if (GUI.Button(new Rect(1268, 729, 147, 33), expandFeed ? "CLOSE FEED" : "ENLARGE FEED", button))
                expandFeed = !expandFeed;
            if (GUI.Button(new Rect(1423, 729, 147, 33), "NEXT ID", button) && Flow.Units.Count > 0)
            {
                int selected = Flow.Units.FindIndex(unit => unit.Id == selectedProductId);
                selectedProductId = Flow.Units[(selected + 1) % Flow.Units.Count].Id;
                followProduct = true;
            }

        }

        void DrawPlantControls()
        {
            bool startEnabled = GUI.enabled;
            GUI.enabled = startEnabled && liveProcess == null;
            bool startClicked = GUI.Button(new Rect(18, 796, 100, 33), liveMode ? "START LIVE" : "START", button);
            GUI.enabled = startEnabled;
            if (startClicked)
            {
                if (liveMode) StartLiveInspection();
                else if (VehicleSortingOpen) vehicleFit.StartRoute();
                else StartLine();
            }
            GUI.enabled = startEnabled && !liveMode;
            string pauseLabel = VehicleSortingOpen && vehicleFit.Paused ? "RESUME" : "PAUSE";
            if (GUI.Button(new Rect(126, 796, 100, 33), pauseLabel, button))
            {
                if (VehicleSortingOpen) vehicleFit.TogglePause();
                else PauseLine();
            }
            if (GUI.Button(new Rect(234, 796, 100, 33), "RESET", button))
            {
                if (VehicleSortingOpen) vehicleFit.ResetRoute();
                else ResetLine();
            }
            GUI.enabled = startEnabled;
            for (int i = 0; i < ViewNames.Length; i++)
            {
                if (!GUI.Button(new Rect(352 + i * 132, 796, 126, 33), ViewNames[i], button)) continue;
                followProduct = false;
                SetView(i);
            }
            if (GUI.Button(new Rect(1276, 796, 145, 33), "SITE VIEW", button))
            {
                followProduct = false;
                SetView(FactoryPlantExpansion.SiteView);
            }
            if (GUI.Button(new Rect(1428, 796, 154, 33), "BODY SHOP", button))
            {
                followProduct = false;
                SetView(BodyShopView);
            }

            UseVlm = GUI.Toggle(new Rect(18, 847, 220, 28), UseVlm, "VLM for next feed", body);
            if (!VehicleSortingOpen)
                followProduct = GUI.Toggle(new Rect(250, 847, 287, 28), followProduct,
                    $"Follow product JB-{selectedProductId:D4}", body);
            bool quality = GUI.Toggle(new Rect(553, 847, 260, 28), performanceMode,
                "QUALITY  /  " + (performanceMode ? "PERFORMANCE" : "HIGH"), body);
            if (quality != performanceMode) SetQuality(quality);
            if (GUI.Button(new Rect(824, 846, 150, 31), "SHADOWS OFF", button))
                foreach (var light in GetComponentsInChildren<Light>(true)) light.shadows = LightShadows.None;
            GUI.enabled = startEnabled && !liveMode;
            if (GUI.Button(new Rect(983, 846, 185, 31), "DEMO SEQUENCE", button)) StartSequence();
            GUI.enabled = startEnabled;
            if (GUI.Button(new Rect(1176, 846, 137, 31), "PACK-OUT", button))
            {
                followProduct = false;
                SetView(FactoryPlantExpansion.DocksView);
            }
            Label(1340, 852, 242, VehicleSortingOpen ? (vehicleFit.Paused ? "PAUSED" : "VEHICLE FLOW") :
                (Running ? "RUNNING" : "PAUSED") + "     /     " + Clock.ToString("F1") + " s", small);

        }

        void DrawVehicleFitPanel(Color border)
        {
            Label(1270, 125, 300, "CAM 01  /  IN-VEHICLE INSPECTION", body);
            var verdict = vehicleFit.Result;
            Color status = vehicleFit.HasResult ? FitColor(verdict) : cyan;
            Label(1270, 151, 298, vehicleFit.HasResult ? "RESULT  /  " + FitLabel(verdict) : vehicleFit.RouteMessage, body);
            Panel(new Rect(1563, 153, 8, 12), status);
            var image = new Rect(1268, 182, 302, 302f * FactoryVehicleFit.ImageHeight / FactoryVehicleFit.ImageWidth);
            Panel(image, new Color(.025f,.041f,.052f));
            if (vehicleFit.Feed) GUI.DrawTexture(image, vehicleFit.Feed);
            if (vehicleFit.HasResult)
            {
                for (int i = 0; i < FactoryVehicleFit.CheckLabels.Length; i++)
                {
                    var measured = vehicleFit.Overlay(i);
                    if (!measured.Visible) continue;
                    RectInt b = measured.Bounds;
                    float x = image.x + image.width * b.x / FactoryVehicleFit.ImageWidth - 3;
                    float y = image.y + image.height * (1f - (float)b.yMax / FactoryVehicleFit.ImageHeight) - 3;
                    float w = image.width * b.width / FactoryVehicleFit.ImageWidth + 6;
                    float h = image.height * b.height / FactoryVehicleFit.ImageHeight + 6;
                    Color color = FitColor(vehicleFit.Check(i));
                    Panel(new Rect(x, y, w, 1), color);
                    Panel(new Rect(x, y + h, w, 1), color);
                    Panel(new Rect(x, y, 1, h), color);
                    Panel(new Rect(x + w, y, 1, h), color);
                }
            }

            for (int i = 0; i < FactoryVehicleFit.CheckLabels.Length; i++)
            {
                float y = 401 + i * 26;
                Label(1270, y, 174, FactoryVehicleFit.CheckLabels[i], small);
                if (vehicleFit.HasResult)
                {
                    Panel(new Rect(1451, y + 5, 4, 11), FitColor(vehicleFit.Check(i)));
                    Label(1464, y, 105, FitLabel(vehicleFit.Check(i)), small);
                }
            }
            Panel(new Rect(1268, 534, 302, 1), border);
            Label(1270, 547, 300, "TEST CONDITIONS", small);
            for (int i = 0; i < FactoryVehicleFit.CaseLabels.Length; i++)
            {
                float x = 1268 + i % 2 * 153;
                float y = 574 + i / 2 * 33;
                bool selected = i == vehicleFit.CurrentCase;
                if (selected) Panel(new Rect(x, y - 2, 147, 2), cyan);
                if (GUI.Button(new Rect(x, y, 147, 28), FactoryVehicleFit.CaseLabels[i], button))
                    vehicleFit.SelectCase(i);
            }
            if (vehicleFit.CanRescan && GUI.Button(new Rect(1421, 640, 147, 28), "SCAN AGAIN", button))
                vehicleFit.StartRoute();
            Label(1270, 698, 298, vehicleFit.RouteMessage, small);
            Label(1270, 726, 298, "JB REMAINS INSTALLED  /  SIMULATION", small);
        }

        Color FitColor(FactoryFitVision.Verdict verdict)
        {
            return verdict == FactoryFitVision.Verdict.Pass ? green :
                verdict == FactoryFitVision.Verdict.Fail ? new Color(1,.33f,.35f) : amber;
        }

        static string FitLabel(FactoryFitVision.Verdict verdict)
        {
            return verdict == FactoryFitVision.Verdict.Pass ? "PASS" :
                verdict == FactoryFitVision.Verdict.Fail ? "FAIL" : "REVIEW";
        }

        static string UnitCaption(FactoryFlow.Unit unit)
        {
            return $"JB-{unit.Id:D4}  /  {unit.SlotCount}S-{(char)('A' + unit.Profile)}";
        }

    }
}
