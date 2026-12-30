using System;
using System.Collections.Generic;
using UnityEngine;

namespace ADDvance
{
    // No model, network, or hardware inference is performed by this demonstration.
    public sealed class FactoryDemo : MonoBehaviour
    {
        public Transform productTemplate, scanBar, pusher, beacon;
        public Camera presentationCamera, inspectionCamera;
        public Renderer resultLamp;
        public Material passMaterial, failMaterial, recheckMaterial, idleMaterial;
        public Transform[] beltMarkers;
        public bool Running { get; private set; }
        public int Inspected { get; private set; }
        public int Failed { get; private set; }
        public int Rechecked { get; private set; }
        public int SortedPass { get; private set; }
        public int SortedFail { get; private set; }
        public int Rescued { get; private set; }
        public int Sequence { get; private set; }
        public string Stage { get; private set; } = "READY";
        public string Verdict { get; private set; } = "WAITING";
        public string Explanation { get; private set; } = "Press START to feed a junction box.";
        public float Confidence { get; private set; }
        public float Clock { get; private set; }
        public bool UseVlm = true;
        public float speed = 1.5f;
        Transform product;
        float stageTime, travel, beltPhase;
        bool defective, uncertain, finalFail, recheckThisUnit;
        int state, view;
        RenderTexture feed;
        readonly Queue<string> history = new Queue<string>();
        GUIStyle title, body, small, number, button;
        Texture2D pixel, controlSurface;
        readonly Color cyan = new Color(.72f,.8f,.86f), green = new Color(.28f,.95f,.66f), amber = new Color(1,.73f,.25f);
        readonly Vector3[] eyes = {new Vector3(14,10,-16), new Vector3(2.5f,4.4f,-4.4f), new Vector3(8.8f,5.7f,-6.2f)};
        readonly Vector3[] targets = {new Vector3(0,1.5f,2), new Vector3(0,1.65f,0), new Vector3(5.1f,1.2f,1.1f)};

        void Awake()
        {
            feed = new RenderTexture(1024,768,24) {name="Simulated inspection camera"};
            inspectionCamera.targetTexture = feed;
            ResetLine();
        }
        void OnDestroy()
        {
            if (inspectionCamera) inspectionCamera.targetTexture = null;
            if (feed) { feed.Release(); Destroy(feed); }
            if (pixel) Destroy(pixel);
            if (controlSurface) Destroy(controlSurface);
        }
        public void StartLine() { Running = true; }
        public void PauseLine() { Running = false; }
        public void SetView(int index) { view = Mathf.Clamp(index,0,2); }
        public void ResetLine()
        {
            Running=false; Inspected=Failed=Rechecked=SortedPass=SortedFail=Rescued=Sequence=0;
            Clock=stageTime=travel=beltPhase=0; state=0; history.Clear();
            if(product) {product.gameObject.SetActive(false); Destroy(product.gameObject);}
            product=null; Stage="READY"; Verdict="WAITING"; Confidence=0;
            Explanation="Press START to feed a junction box.";
            scanBar.gameObject.SetActive(false); pusher.localPosition=new Vector3(4.1f,1.48f,-1.18f);
            resultLamp.sharedMaterial=idleMaterial;
            UpdateBelts(0);
        }
        void Update()
        {
            if(Running) AdvanceSimulation(Time.deltaTime);
            UpdateViewport();
            float blend=1-Mathf.Exp(-Time.unscaledDeltaTime*4);
            presentationCamera.transform.position=Vector3.Lerp(presentationCamera.transform.position,eyes[view],blend);
            var rotation=Quaternion.LookRotation(targets[view]-presentationCamera.transform.position);
            presentationCamera.transform.rotation=Quaternion.Slerp(presentationCamera.transform.rotation,rotation,blend);
        }
        void UpdateViewport()
        {
            // Same fitted reference space as OnGUI, including ultrawide / 16:9 / 16:10 screens.
            float s=Mathf.Min(Screen.width/1440f,Screen.height/900f);
            float ox=(Screen.width-1440*s)*.5f, oy=(Screen.height-900*s)*.5f;
            presentationCamera.pixelRect=new Rect(ox+24*s,oy+138*s,1016*s,568*s);
        }
        public void AdvanceSimulation(float dt)
        {
            if(!Running || dt<=0) return;
            Clock+=dt; stageTime+=dt;
            bool beltMoving=state==0||state==1||state==5;
            if(beltMoving) UpdateBelts(dt);
            if(state==0) { Spawn(); return; }
            if(state==1)
            {
                product.position=Vector3.MoveTowards(product.position,new Vector3(0,1.34f,0),speed*dt);
                if(product.position.x>=-.001f) Transition(2,"CAPTURE","Camera trigger / simulated image acquisition");
            }
            else if(state==2)
            {
                scanBar.gameObject.SetActive(true);
                scanBar.localPosition=new Vector3(Mathf.Lerp(-.55f,.55f,Mathf.Clamp01(stageTime/.85f)),1.85f,0);
                if(stageTime>=.85f) {scanBar.gameObject.SetActive(false); Transition(3,"EDGE AI · SIM","Scripted fuse / relay inspection");}
            }
            else if(state==3 && stageTime>=1.2f)
            {
                Confidence=uncertain?.67f:(defective?.97f:.98f);
                if(uncertain && recheckThisUnit)
                {
                    Rechecked++; Verdict="RECHECK"; resultLamp.sharedMaterial=recheckMaterial;
                    Transition(4,"VLM · SIM","Low confidence: selective scripted VLM review");
                }
                else FinishInspection(uncertain || defective,uncertain?"VLM disabled: conservative reject":"Edge simulation: component layout checked");
            }
            else if(state==4 && stageTime>=2.2f)
            {
                if(!defective) Rescued++;
                Confidence=defective?.94f:.96f;
                FinishInspection(defective,defective?"VLM simulation: missing fuse confirmed":"VLM simulation: glare only; layout accepted");
            }
            else if(state==5)
            {
                product.position=Vector3.MoveTowards(product.position,new Vector3(4.1f,1.34f,0),speed*dt);
                if(product.position.x>=4.099f) Transition(6,finalFail?"REJECT TRANSFER":"PASS TRANSFER",Explanation);
            }
            else if(state==6)
            {
                if(finalFail)
                {
                    float t=Mathf.Clamp01(stageTime/1.4f);
                    product.position=new Vector3(4.1f,1.34f,Mathf.Lerp(0,2.6f,Mathf.SmoothStep(0,1,t)));
                    pusher.localPosition=new Vector3(4.1f,1.48f,Mathf.Lerp(-1.18f,1.95f,Mathf.Sin(t*Mathf.PI*.5f)));
                    if(t>=1) {SortedFail++; Transition(7,"ACTUATOR RETURN",Explanation);}
                }
                else
                {
                    product.position=Vector3.MoveTowards(product.position,new Vector3(8.6f,1.34f,0),speed*dt);
                    UpdateBelts(dt);
                    if(product.position.x>=8.599f) {SortedPass++; Transition(7,"RELEASE",Explanation);}
                }
            }
            else if(state==7)
            {
                pusher.localPosition=Vector3.MoveTowards(pusher.localPosition,new Vector3(4.1f,1.48f,-1.18f),5*dt);
                if(stageTime>=.8f)
                {
                    Destroy(product.gameObject); product=null; Transition(0,"FEED NEXT","Next scripted sample");
                }
            }
        }
        void Spawn()
        {
            Sequence++; int sample=(Sequence-1)%10;
            uncertain=sample==2||sample==6; defective=sample==1||sample==6||sample==8;
            recheckThisUnit=UseVlm; finalFail=false;
            product=Instantiate(productTemplate,transform); product.name="JB-"+Sequence.ToString("D4");
            product.position=new Vector3(-7.7f,1.34f,0); product.gameObject.SetActive(true);
            // Visible fault matches the scripted ground truth; it is not image-derived.
            var fuse=product.Find("Fuse_5"); if(fuse && defective) fuse.gameObject.SetActive(false);
            Verdict="PENDING"; Confidence=0; resultLamp.sharedMaterial=idleMaterial;
            Transition(1,"INFEED","JB-"+Sequence.ToString("D4")+" approaching inspection cell");
        }
        void FinishInspection(bool rejected,string reason)
        {
            finalFail=rejected; Inspected++; if(rejected) Failed++;
            Verdict=rejected?"FAIL":"PASS"; resultLamp.sharedMaterial=rejected?failMaterial:passMaterial;
            history.Enqueue("JB-"+Sequence.ToString("D4")+"   "+Verdict+"   "+(uncertain&&recheckThisUnit?"EDGE > VLM":"EDGE"));
            while(history.Count>5) history.Dequeue();
            Transition(5,"SORT ROUTING",reason);
        }
        void Transition(int next,string label,string explanation) {state=next; stageTime=0; Stage=label; Explanation=explanation;}
        void UpdateBelts(float dt)
        {
            beltPhase=Mathf.Repeat(beltPhase+speed*dt,.35f);
            for(int i=0;i<beltMarkers.Length;i++) beltMarkers[i].localPosition=new Vector3(-8.5f+i*.35f+beltPhase,1.295f,0);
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
        void Metric(float x,string caption,string value,Color accent)
        {
            Panel(new Rect(x,98,245,78),new Color(.075f,.095f,.115f));
            Panel(new Rect(x,98,245,2),accent);
            Label(x+16,109,215,caption,small);Label(x+16,131,215,value,number);
        }
        void OnGUI()
        {
            Styles();var old=GUI.matrix;var oldColor=GUI.color;
            float s=Mathf.Min(Screen.width/1440f,Screen.height/900f);
            GUI.matrix=Matrix4x4.TRS(new Vector3((Screen.width-1440*s)/2,(Screen.height-900*s)/2,0),Quaternion.identity,Vector3.one*s);
            var ink=new Color(.04f,.055f,.07f,.99f);
            Panel(new Rect(0,0,1440,82),ink);
            Label(26,13,800,"ADDvance / FACTORY VISION",title);
            Label(28,47,850,"AUTOMOTIVE ELECTRICAL SYSTEMS   /   INSPECTION CELL 01",small);
            Label(1090,20,330,"Simulation only / no live AI",body);
            Panel(new Rect(0,82,1440,112),ink);
            Metric(24,"INSPECTED",Inspected.ToString("D3"),cyan);
            Metric(281,"DEFECT RATE",(Inspected==0?0:100f*Failed/Inspected).ToString("F1")+"%",cyan);
            Metric(538,"VLM RECHECK",(Inspected+(Verdict=="RECHECK"?1:0)==0?0:100f*Rechecked/(Inspected+(Verdict=="RECHECK"?1:0))).ToString("F1")+"%",amber);
            Metric(795,"SORTED  PASS / FAIL",SortedPass+" / "+SortedFail,cyan);
            // Opaque gutters frame a dedicated 3D viewport. No panels cover the inspection cell.
            Panel(new Rect(0,194,24,568),ink);Panel(new Rect(1040,82,400,680),ink);
            Label(1072,104,330,"INSPECTION CAMERA / SIM",body);
            if(feed)GUI.DrawTexture(new Rect(1072,145,344,258),feed,ScaleMode.ScaleToFit,false);
            Label(1072,412,330,"JB-"+Sequence.ToString("D4")+"   /   "+Stage,small);
            GUI.color=Verdict=="FAIL"?new Color(1,.35f,.3f):Verdict=="RECHECK"?amber:Verdict=="PASS"?green:cyan;
            Label(1072,441,330,Verdict,title);GUI.color=Color.white;
            Label(1072,480,330,"Scripted confidence   "+(Confidence*100).ToString("F0")+"%",small);
            GUI.Label(new Rect(1072,514,328,64),Explanation,new GUIStyle(body){wordWrap=true});
            Panel(new Rect(1072,588,344,1),new Color(.22f,.26f,.3f));
            Label(1072,601,330,"RECENT DECISIONS",small);
            int y=630;foreach(string item in history){Label(1072,y,330,item,small);y+=24;}
            Panel(new Rect(0,762,1440,138),ink);
            Label(26,769,1000,"01 INFEED     /     02 EDGE INSPECTION     /     03 SORTING     /     04 OUTFEED",small);
            if(GUI.Button(new Rect(24,806,104,40),Running?"RUNNING":"START",button))StartLine();
            if(GUI.Button(new Rect(138,806,104,40),"PAUSE",button))PauseLine();
            if(GUI.Button(new Rect(252,806,104,40),"RESET",button))ResetLine();
            string[] views={"01  FACTORY","02  INSPECTION","03  SORTING"};
            for(int i=0;i<3;i++)
            {
                GUI.color=view==i?new Color(.72f,.82f,.9f):Color.white;
                if(GUI.Button(new Rect(396+i*165,806,153,40),views[i],button))SetView(i);
            }
            GUI.color=Color.white;
            UseVlm=GUI.Toggle(new Rect(922,814,494,32),UseVlm,(UseVlm?"[ON] ":"[OFF] ")+"Selective VLM (simulated)",body);
            Label(26,865,1390,(Running?"LINE RUNNING":"LINE STOPPED")+"   /   "+Clock.ToString("F1")+" s   /   Scripted samples / no model execution / no hardware connection",small);
            GUI.color=oldColor;GUI.matrix=old;
        }
    }
}
