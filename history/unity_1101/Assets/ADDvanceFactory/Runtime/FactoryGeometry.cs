using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;

namespace ADDvance
{
    public static class FactoryGeometry
    {
        static Transform root;
        static Material steel, dark, belt, white, yellow, cyan, red, green, amber, floor, blue;
        public static readonly List<Material> Materials=new List<Material>();
        public static readonly List<Mesh> Meshes=new List<Mesh>();
        static readonly Dictionary<string,Mesh> rounded=new Dictionary<string,Mesh>();
        static Material Mat(string name,Color color,float metal=0,float smooth=.4f,bool emission=false)
        {
            var shader=Shader.Find(GraphicsSettings.currentRenderPipeline?"Universal Render Pipeline/Lit":"Standard");
            var m=new Material(shader){name=name,color=color};
            m.SetFloat("_Metallic",metal); m.SetFloat("_Smoothness",smooth); m.SetFloat("_Glossiness",smooth);
            if(emission){m.EnableKeyword("_EMISSION");m.SetColor("_EmissionColor",color*2);}
            Materials.Add(m);return m;
        }
        static GameObject Box(string name,Vector3 pos,Vector3 size,Material material,Transform parent=null,float bevel=0)
        {
            GameObject o;
            if(bevel>0)
            {
                o=new GameObject(name); var mf=o.AddComponent<MeshFilter>();
                string key=size.ToString("F3")+bevel;
                if(!rounded.TryGetValue(key,out var mesh)){mesh=Rounded(size,bevel); rounded[key]=mesh; Meshes.Add(mesh);}
                mf.sharedMesh=mesh; o.AddComponent<MeshRenderer>().sharedMaterial=material;
            }
            else {o=GameObject.CreatePrimitive(PrimitiveType.Cube);o.name=name;o.transform.localScale=size;o.GetComponent<Renderer>().sharedMaterial=material;}
            o.transform.SetParent(parent?parent:root,false);o.transform.localPosition=pos;
            if(size.y<.025f)o.GetComponent<Renderer>().shadowCastingMode=ShadowCastingMode.Off;
            return o;
        }
        static GameObject Cylinder(string name,Vector3 pos,Vector3 size,Material m,Transform parent=null, bool across=false)
        {
            var o=GameObject.CreatePrimitive(PrimitiveType.Cylinder);o.name=name;o.transform.SetParent(parent?parent:root,false);
            o.transform.localPosition=pos;o.transform.localScale=size;if(across)o.transform.localRotation=Quaternion.Euler(90,0,0);
            o.GetComponent<Renderer>().sharedMaterial=m;return o;
        }
        // Rounded housing mesh: projected subdivided cube faces, with smooth corner normals.
        static Mesh Rounded(Vector3 size,float radius)
        {
            var v=new List<Vector3>();var n=new List<Vector3>();var uv=new List<Vector2>();var tris=new List<int>();
            Vector3 half=size*.5f, inner=half-Vector3.one*radius;
            var normals=new[]{Vector3.right,Vector3.left,Vector3.up,Vector3.down,Vector3.forward,Vector3.back};
            foreach(var normal in normals)
            {
                Vector3 u=Vector3.Cross(normal,Mathf.Abs(normal.y)>.5f?Vector3.forward:Vector3.up).normalized;
                Vector3 w=Vector3.Cross(normal,u);int start=v.Count; const int steps=8;
                for(int y=0;y<=steps;y++)for(int x=0;x<=steps;x++)
                {
                    Vector3 p=normal+u*(2f*x/steps-1)+w*(2f*y/steps-1);p=Vector3.Scale(p,half);
                    Vector3 q=new Vector3(Mathf.Clamp(p.x,-inner.x,inner.x),Mathf.Clamp(p.y,-inner.y,inner.y),Mathf.Clamp(p.z,-inner.z,inner.z));
                    Vector3 nn=(p-q).normalized;v.Add(q+nn*radius);n.Add(nn);uv.Add(new Vector2(x/(float)steps,y/(float)steps));
                }
                for(int y=0;y<steps;y++)for(int x=0;x<steps;x++)
                {int a=start+y*(steps+1)+x;tris.Add(a);tris.Add(a+1);tris.Add(a+steps+2);tris.Add(a);tris.Add(a+steps+2);tris.Add(a+steps+1);}
            }
            var mesh=new Mesh{name="Bevelled industrial housing"};mesh.SetVertices(v);mesh.SetNormals(n);mesh.SetUVs(0,uv);mesh.SetTriangles(tris,0);mesh.RecalculateBounds();return mesh;
        }
        static void Text(string content,Vector3 pos,float size,Color color,Transform parent=null,Vector3? rotation=null)
        {
            var o=new GameObject("Label "+content);o.transform.SetParent(parent?parent:root,false);o.transform.localPosition=pos;
            o.transform.localRotation=Quaternion.Euler(rotation??Vector3.zero);
            var t=o.AddComponent<TextMesh>();t.text=content;t.characterSize=size*.1f;t.fontSize=64;t.anchor=TextAnchor.MiddleCenter;t.color=color;
        }
        static Light Lamp(string name,Vector3 pos,Color color,float intensity,LightType type=LightType.Point)
        {
            var o=new GameObject(name);o.transform.SetParent(root,false);o.transform.localPosition=pos;
            var l=o.AddComponent<Light>();l.type=type;l.color=color;l.intensity=intensity;l.range=12;return l;
        }
        public static FactoryDemo Build()
        {
            Materials.Clear();Meshes.Clear();rounded.Clear();
            root=new GameObject("ADDvance | Automotive Inspection Factory").transform;
            var demo=root.gameObject.AddComponent<FactoryDemo>();
            steel=Mat("Brushed stainless steel",new Color(.48f,.57f,.63f),.78f,.65f);
            dark=Mat("Graphite powder coat",new Color(.065f,.085f,.105f),.35f,.38f);
            belt=Mat("Carbon conveyor rubber",new Color(.032f,.042f,.048f),.05f,.26f);
            white=Mat("Machine enamel",new Color(.76f,.83f,.85f),.3f,.65f);
            yellow=Mat("Safety yellow",new Color(.98f,.66f,.08f),.15f,.45f);
            cyan=Mat("Cyan status LED",new Color(.05f,.75f,.95f),0,.5f,true);
            green=Mat("Pass LED",new Color(.08f,.95f,.45f),0,.5f,true);
            red=Mat("Reject LED",new Color(1,.12f,.08f),0,.5f,true);
            amber=Mat("Recheck LED",new Color(1,.58f,.06f),0,.5f,true);
            blue=Mat("Industrial blue",new Color(.035f,.23f,.42f),.35f,.55f);
            floor=Mat("Satin concrete",new Color(.39f,.43f,.46f),.05f,.28f);
            Environment();
            Conveyor(Vector3.zero,17.4f,false);
            Conveyor(new Vector3(4.1f,0,2.1f),3.4f,true);
            var markers=new List<Transform>();
            for(int i=0;i<49;i++)markers.Add(Box("Moving belt cleat",new Vector3(-8.5f+i*.35f,1.295f,0),new Vector3(.018f,.012f,1.25f),dark).transform);
            demo.beltMarkers=markers.ToArray();
            InspectionCell(demo); Sorting(demo); Product(demo);
            CameraRig(demo);
            demo.passMaterial=green;demo.failMaterial=red;demo.recheckMaterial=amber;demo.idleMaterial=cyan;
            Text("01 / INFEED",new Vector3(-6, .035f,-2),.23f,Color.white,null,new Vector3(90,0,0));
            Text("02 / EDGE INSPECTION",new Vector3(0,.035f,-2.5f),.2f,Color.white,null,new Vector3(90,0,0));
            Text("03 / AUTOMATIC SORTING",new Vector3(5.5f,.035f,-3),.2f,Color.white,null,new Vector3(90,0,0));
            // Existing simulation is transform driven. Decorative geometry never participates in physics.
            foreach(var collider in root.GetComponentsInChildren<Collider>(true))Object.DestroyImmediate(collider);
            return demo;
        }
        static void Environment()
        {
            // Only the architectural envelope expands. All functional line coordinates stay unchanged.
            Box("Factory concrete floor 44 x 34m",new Vector3(0,-.13f,2),new Vector3(44,.25f,34),floor);
            for(int x=-22;x<=22;x+=4)Box("Concrete joint",new Vector3(x,.002f,2),new Vector3(.012f,.003f,34),dark);
            for(int z=-14;z<=18;z+=4)Box("Concrete joint",new Vector3(0,.002f,z),new Vector3(44,.003f,.012f),dark);
            var lane=Mat("Work zone epoxy",new Color(.25f,.31f,.35f),.08f,.32f);
            Box("Inspection production island",new Vector3(0,.006f,.8f),new Vector3(21,.008f,8.6f),lane);
            foreach(float z in new[]{-3.5f,5.1f})Box("Continuous island boundary",new Vector3(0,.015f,z),new Vector3(21,.01f,.055f),yellow);
            foreach(float x in new[]{-10.5f,10.5f})Box("Island end boundary",new Vector3(x,.015f,.8f),new Vector3(.055f,.01f,8.6f),yellow);
            Box("Back wall",new Vector3(0,4.5f,16),new Vector3(44,9,.25f),white);
            Box("Left wall",new Vector3(-22,4.5f,2),new Vector3(.25f,9,28),white);
            Box("Wall service plinth",new Vector3(0,.75f,15.8f),new Vector3(44,1.5f,.12f),blue);
            for(int x=-20;x<=20;x+=5)
            {
                Box("Hall structural column",new Vector3(x,4.4f,15.5f),new Vector3(.32f,8.8f,.38f),steel);
                Box("Roof main truss",new Vector3(x,8.6f,7),new Vector3(.18f,.3f,18),steel);
                for(int z=1;z<=13;z+=6)
                {
                    // Cutaway roof over the central bays keeps the manufacturing interior readable.
                    if(Mathf.Abs(x)>=15)Box("Ceiling acoustic bay",new Vector3(x,8.9f,z),new Vector3(4.7f,.08f,5.7f),white);
                    Box("Industrial luminaire",new Vector3(x,8.3f,z),new Vector3(2.7f,.14f,.38f),dark);
                    Box("Neutral LED diffuser",new Vector3(x,8.21f,z),new Vector3(2.5f,.025f,.3f),white);
                }
                Box("Roof service cable tray",new Vector3(x,7.9f,8),new Vector3(.4f,.12f,16),dark);
            }
            // A few broad fills avoid the original row of overlapping, saturated point lights.
            foreach(float x in new[]{-10f,0f,10f})
            {
                var l=Lamp("Overhead neutral wash",new Vector3(x,7,4),new Color(.92f,.96f,1),12);
                l.range=18;
            }
            var sun=Lamp("Factory key light",new Vector3(0,9,-3),new Color(1,.97f,.93f),1.8f,LightType.Directional);
            sun.transform.rotation=Quaternion.Euler(52,-28,0);sun.shadows=LightShadows.Soft;sun.shadowStrength=.75f;
            RenderSettings.ambientMode=AmbientMode.Trilight;
            RenderSettings.ambientSkyColor=new Color(.62f,.68f,.74f);
            RenderSettings.ambientEquatorColor=new Color(.4f,.45f,.5f);
            RenderSettings.ambientGroundColor=new Color(.24f,.27f,.3f);
            RenderSettings.fog=true;RenderSettings.fogColor=new Color(.65f,.7f,.74f);
            RenderSettings.fogMode=FogMode.Exponential;RenderSettings.fogDensity=.003f;
            Box("Brand sign panel",new Vector3(0,5.5f,15.7f),new Vector3(15,1.8f,.14f),dark,null,.05f);
            Text("ADDvance / FACTORY VISION",new Vector3(0,5.8f,15.59f),.46f,Color.white);
            Text("AUTOMOTIVE ELECTRICAL SYSTEMS   /   DEMONSTRATION HALL",new Vector3(0,5.15f,15.58f),.16f,Color.white);
            // Rear perimeter fence with wire mesh; access openings at both ends of the line.
            for(int x=-10;x<=8;x+=2)FenceBay(x,5.1f);
            for(int x=-20;x<=20;x+=5)
            {
                Box("Utility cabinet",new Vector3(x,1.3f,14.8f),new Vector3(1.4f,2.6f,.7f),white,null,.04f);
                Box("Service door",new Vector3(x,1.35f,14.43f),new Vector3(1.25f,2.35f,.035f),steel);
                Box("Service handle",new Vector3(x+.46f,1.4f,14.39f),new Vector3(.03f,.3f,.035f),dark);
                for(int j=0;j<5;j++)Box("Cabinet louvre",new Vector3(x,.4f+j*.07f,14.4f),new Vector3(.65f,.025f,.02f),dark);
            }
            // Peripheral workstations are scenery, clearly separate from the active inspection line.
            foreach(float x in new[]{-12f,-5f,2f,9f})
            {
                Box("Peripheral assembly bench",new Vector3(x,1.05f,10),new Vector3(3.6f,.15f,1.5f),steel,null,.03f);
                foreach(float dx in new[]{-1.5f,1.5f})Box("Bench support",new Vector3(x+dx,.5f,10),new Vector3(.1f,1,1.25f),dark);
                Box("Assembly station backboard",new Vector3(x,1.9f,10.6f),new Vector3(3.6f,1.5f,.12f),white);
                Box("Bench task light",new Vector3(x,2.8f,10.3f),new Vector3(3.4f,.08f,.15f),steel);
                for(int i=0;i<4;i++)Box("Parts tote",new Vector3(x-1.2f+i*.8f,1.3f,10),new Vector3(.6f,.35f,.8f),blue,null,.03f);
                Text("ASSEMBLY / BUFFER",new Vector3(x,2.1f,10.52f),.14f,new Color(.18f,.23f,.28f));
            }
            foreach(float x in new[]{-15f,14f})
            {
                for(int level=0;level<3;level++)
                {
                    Box("Material rack shelf",new Vector3(x,.25f+level*.95f,4),new Vector3(3,.1f,1.4f),steel);
                    for(int i=0;i<3;i++)Box("Returnable material bin",new Vector3(x-.95f+i*.95f,.55f+level*.95f,4),new Vector3(.8f,.5f,1.1f),blue,null,.03f);
                }
                foreach(float dx in new[]{-1.5f,1.5f})Box("Rack upright",new Vector3(x+dx,1.5f,4),new Vector3(.1f,3,.1f),dark);
            }
            Text("04 / OUTFEED",new Vector3(8.3f,.035f,-2.1f),.19f,Color.white,null,new Vector3(90,0,0));
            for(int x=-18;x<=18;x+=2)Box("Pedestrian aisle marking",new Vector3(x,.015f,-6),new Vector3(1.2f,.01f,.08f),white);
            var probe=new GameObject("Hall reflection probe").AddComponent<ReflectionProbe>();
            probe.transform.SetParent(root,false);probe.transform.position=new Vector3(0,3,1);
            probe.mode=ReflectionProbeMode.Realtime;probe.refreshMode=ReflectionProbeRefreshMode.OnAwake;
            probe.timeSlicingMode=ReflectionProbeTimeSlicingMode.AllFacesAtOnce;
            probe.resolution=128;probe.size=new Vector3(44,16,34);probe.boxProjection=true;
            probe.cullingMask=~(1<<2);probe.intensity=.65f;
        }
        static void FenceBay(float x,float z)
        {
            Box("Safety fence post",new Vector3(x,.85f,z),new Vector3(.065f,1.7f,.065f),yellow);
            foreach(float y in new[]{.2f,1.65f})Box("Fence frame",new Vector3(x+1,y,z),new Vector3(2,.045f,.045f),dark);
            for(int i=1;i<10;i++)Box("Fence vertical wire",new Vector3(x+i*.2f,.92f,z),new Vector3(.009f,1.4f,.009f),steel);
            for(int i=1;i<7;i++)Box("Fence horizontal wire",new Vector3(x+1,.2f+i*.2f,z),new Vector3(2,.009f,.009f),steel);
        }
        static void Conveyor(Vector3 pos,float length,bool branch)
        {
            var group=new GameObject(branch?"Reject spur conveyor":"Main assembly conveyor").transform;group.SetParent(root,false);group.localPosition=pos;
            if(branch)group.localRotation=Quaternion.Euler(0,90,0);
            Box("Textured belt",new Vector3(0,1.24f,0),new Vector3(length,.1f,1.3f),belt,group,.035f);
            foreach(float z in new[]{-.77f,.77f})
            {
                Box("Aluminium side extrusion",new Vector3(0,1.12f,z),new Vector3(length,.24f,.13f),steel,group,.025f);
                Box("Guide rail",new Vector3(0,1.42f,z),new Vector3(length,.07f,.045f),white,group);
                Box("Extrusion groove",new Vector3(0,1.14f,z+Mathf.Sign(z)*.068f),new Vector3(length,.025f,.008f),dark,group);
                for(float x=-length/2+.5f;x<length/2;x+=2)
                {
                    Box("Conveyor leg",new Vector3(x,.55f,z),new Vector3(.12f,1.1f,.12f),steel,group);
                    Cylinder("Levelling foot",new Vector3(x,.06f,z),new Vector3(.26f,.06f,.26f),dark,group);
                    Box("Cross brace",new Vector3(x,.4f,0),new Vector3(.08f,.09f,1.55f),steel,group);
                    Cylinder("Rail bolt",new Vector3(x,1.12f,z+Mathf.Sign(z)*.075f),new Vector3(.06f,.015f,.06f),dark,group,true);
                }
            }
            foreach(float x in new[]{-length/2+.12f,length/2-.12f})Cylinder("Drive roller",new Vector3(x,1.18f,0),new Vector3(.25f,.77f,.25f),steel,group,true);
            Cylinder("Drive motor",new Vector3(-length/2+.45f,1,-1),new Vector3(.34f,.3f,.34f),blue,group,true);
            for(float x=-length/2+.25f;x<length/2;x+=.35f)Cylinder("Return roller",new Vector3(x,1.05f,0),new Vector3(.11f,.67f,.11f),dark,group,true);
        }
        static void InspectionCell(FactoryDemo d)
        {
            foreach(float x in new[]{-1.1f,1.1f})foreach(float z in new[]{-1.1f,1.1f})
            {
                Box("Inspection gantry extrusion",new Vector3(x,1.6f,z),new Vector3(.13f,3.2f,.13f),steel);
                Box("Gantry base plate",new Vector3(x,.06f,z),new Vector3(.4f,.1f,.4f),dark);
            }
            foreach(float z in new[]{-1.1f,1.1f})Box("Gantry top beam",new Vector3(0,3.15f,z),new Vector3(2.4f,.18f,.18f),steel);
            foreach(float x in new[]{-1.1f,1.1f})Box("Cross beam",new Vector3(x,3.15f,0),new Vector3(.18f,.18f,2.3f),steel);
            Box("Camera cross rail",new Vector3(0,2.98f,0),new Vector3(.15f,.15f,2.2f),dark);
            Box("Industrial vision camera",new Vector3(0,2.78f,0),new Vector3(.45f,.32f,.4f),blue,null,.045f);
            Cylinder("Camera lens barrel",new Vector3(0,2.52f,0),new Vector3(.24f,.12f,.24f),dark);
            Cylinder("Optical lens",new Vector3(0,2.39f,0),new Vector3(.18f,.015f,.18f),cyan);
            Box("Camera trigger LED",new Vector3(.235f,2.8f,-.1f),new Vector3(.012f,.04f,.05f),green);
            foreach(float x in new[]{-.67f,.67f})Box("Diffuse machine vision light",new Vector3(x,2.34f,0),new Vector3(.12f,.08f,1.3f),white);
            Lamp("Inspection task light",new Vector3(0,2.25f,0),Color.white,4);
            Box("Photoeye sensor",new Vector3(-.6f,1.5f,-.85f),new Vector3(.18f,.15f,.12f),blue);
            Box("Sensor mounting bracket",new Vector3(-.6f,1.35f,-.9f),new Vector3(.08f,.3f,.08f),steel);
            Cylinder("Photoeye glass",new Vector3(-.6f,1.5f,-.775f),new Vector3(.055f,.02f,.055f),red,null,true);
            Box("Camera cable trunk",new Vector3(0,3.28f,.5f),new Vector3(.08f,.06f,1.4f),dark);
            foreach(float x in new[]{-1.1f,1.1f})foreach(float z in new[]{-1.1f,1.1f})
                foreach(float dx in new[]{-.12f,.12f})Cylinder("Gantry anchor bolt",new Vector3(x+dx,.12f,z),new Vector3(.045f,.025f,.045f),steel);
            d.scanBar=Box("Simulated optical scan",new Vector3(0,1.85f,0),new Vector3(.025f,.015f,.95f),cyan).transform;
            d.scanBar.gameObject.SetActive(false);
            Box("Edge compute cabinet",new Vector3(-2.2f,.9f,1.9f),new Vector3(.95f,1.8f,.7f),white,null,.06f);
            Box("Fanless edge computer",new Vector3(-2.2f,1.9f,1.9f),new Vector3(.85f,.22f,.6f),dark,null,.025f);
            for(int i=0;i<12;i++)Box("Heat sink fin",new Vector3(-2.58f+i*.067f,2.04f,1.9f),new Vector3(.025f,.12f,.58f),steel);
            Box("HMI screen bezel",new Vector3(-2.2f,2.35f,1.6f),new Vector3(1.15f,.7f,.09f),dark,null,.035f);
            Box("HMI screen",new Vector3(-2.2f,2.35f,1.545f),new Vector3(1.03f,.57f,.015f),blue);
            Text("EDGE AI\nSIMULATION",new Vector3(-2.2f,2.35f,1.53f),.115f,Color.white);
            Text("INSPECTION CELL 01",new Vector3(0,3.17f,-1.205f),.14f,Color.white);
            Cylinder("Beacon pole",new Vector3(1.1f,3.5f,1.1f),new Vector3(.045f,.35f,.045f),dark);
            d.resultLamp=Cylinder("Inspection stack lamp",new Vector3(1.1f,3.9f,1.1f),new Vector3(.17f,.16f,.17f),cyan).GetComponent<Renderer>();
        }
        static void Sorting(FactoryDemo d)
        {
            Box("Reject actuator mount",new Vector3(4.1f,1.35f,-1.7f),new Vector3(1.3f,.3f,.9f),blue,null,.05f);
            Box("Pneumatic cylinder",new Vector3(4.1f,1.48f,-1.6f),new Vector3(.35f,.22f,.8f),steel,null,.035f);
            d.pusher=Box("Moving reject paddle",new Vector3(4.1f,1.48f,-1.18f),new Vector3(1.1f,.3f,.12f),yellow,null,.025f).transform;
            Box("Pass collection table",new Vector3(8.9f,.6f,0),new Vector3(.6f,1.2f,1.8f),white);
            Box("Reject collection tray",new Vector3(4.1f,1.1f,3.3f),new Vector3(1.7f,.3f,.7f),steel,null,.04f);
            Text("PASS / OUTFEED",new Vector3(8.1f,2.05f,1.05f),.18f,new Color(.2f,1,.6f));
            Text("REJECT / NG",new Vector3(4.1f,2.05f,3.6f),.18f,new Color(1,.3f,.2f));
            for(int i=0;i<12;i++)
            {
                var stripe=Box("Hazard stripe",new Vector3(3.56f+i*.1f,1.645f,-1.18f),new Vector3(.055f,.008f,.12f),dark,d.pusher);
                stripe.transform.localPosition=new Vector3(-.5f+i*.09f,.154f,0);stripe.transform.localRotation=Quaternion.Euler(0,25,0);
            }
        }
        static void Product(FactoryDemo d)
        {
            var p=new GameObject("Junction box master (inactive)").transform;p.SetParent(root,false);
            var plastic=Mat("PA66 moulded housing",new Color(.07f,.075f,.08f),.05f,.3f);
            var fuseRed=Mat("Red 10A fuse",new Color(.82f,.08f,.06f),.1f,.65f);
            var fuseBlue=Mat("Blue 15A fuse",new Color(.02f,.36f,.9f),.1f,.65f);
            var fuseYellow=Mat("Yellow 20A fuse",new Color(.97f,.76f,.08f),.1f,.65f);
            var fuseGreen=Mat("Green 30A fuse",new Color(.09f,.65f,.28f),.1f,.65f);
            var copper=Mat("Tin plated contact",new Color(.66f,.68f,.6f),.85f,.75f);
            Box("Pallet",new Vector3(0,-.015f,0),new Vector3(1.38f,.06f,1.07f),steel,p,.025f);
            Box("Moulded junction box",new Vector3(0,.13f,0),new Vector3(1.12f,.24f,.82f),plastic,p,.055f);
            Box("Recessed component deck",new Vector3(0,.26f,0),new Vector3(1.01f,.045f,.71f),dark,p,.02f);
            foreach(float z in new[]{-.4f,.4f})Box("Housing lip",new Vector3(0,.29f,z),new Vector3(1.1f,.12f,.045f),plastic,p);
            foreach(float x in new[]{-.54f,.54f})Box("Housing lip",new Vector3(x,.29f,0),new Vector3(.045f,.12f,.8f),plastic,p);
            for(int i=0;i<12;i++)
            {
                float x=-.39f+(i%6)*.155f,z=-.23f+(i/6)*.19f;
                Box("Fuse socket",new Vector3(x,.3f,z),new Vector3(.13f,.055f,.15f),plastic,p);
                var f=new GameObject("Fuse_"+i).transform;f.SetParent(p,false);f.localPosition=new Vector3(x,.34f,z);
                foreach(float fx in new[]{-.035f,.035f})Box("Fuse blade",new Vector3(fx,.01f,0),new Vector3(.014f,.09f,.055f),copper,f);
                Material[] colors={fuseRed,fuseBlue,fuseYellow,fuseGreen};
                Box("Fuse body",new Vector3(0,.075f,0),new Vector3(.115f,.1f,.115f),colors[i%4],f,.015f);
                Box("Fuse test point",new Vector3(0,.13f,0),new Vector3(.05f,.008f,.025f),copper,f);
                Text(new[]{"10","15","20","30"}[i%4],new Vector3(0,.138f,.025f),.027f,Color.white,f,new Vector3(90,0,0));
            }
            for(int i=0;i<3;i++)
            {
                float x=-.33f+i*.33f;
                Box("Relay socket",new Vector3(x,.32f,.23f),new Vector3(.29f,.07f,.26f),plastic,p,.012f);
                Box("Relay "+i,new Vector3(x,.48f,.23f),new Vector3(.25f,.28f,.23f),i==1?blue:dark,p,.025f);
                Text("12V",new Vector3(x,.626f,.23f),.04f,Color.white,p,new Vector3(90,0,0));
            }
            foreach(float x in new[]{-.48f,.48f})foreach(float z in new[]{-.34f,.34f})Cylinder("Housing screw",new Vector3(x,.365f,z),new Vector3(.045f,.012f,.045f),steel,p);
            for(int i=0;i<10;i++)Box("Connector rib",new Vector3(-.44f+i*.1f,.13f,-.46f),new Vector3(.035f,.16f,.12f),plastic,p);
            foreach(float x in new[]{-.57f,.57f})
            {
                Box("Housing latch",new Vector3(x,.2f,.1f),new Vector3(.07f,.12f,.18f),plastic,p,.01f);
                for(int i=0;i<4;i++)Box("Moulded side rib",new Vector3(x,.13f,-.25f+i*.16f),new Vector3(.06f,.15f,.025f),plastic,p);
            }
            Box("Serial label",new Vector3(.13f,.255f,-.42f),new Vector3(.3f,.012f,.1f),white,p);
            p.gameObject.SetActive(false);d.productTemplate=p;
        }
        static void CameraRig(FactoryDemo d)
        {
            // Clear the complete output, including pillarbox gutters outside the fitted dashboard.
            var background=new GameObject("Dashboard background camera");background.transform.SetParent(root,false);
            var clear=background.AddComponent<Camera>();clear.cullingMask=0;clear.depth=-100;
            clear.clearFlags=CameraClearFlags.SolidColor;clear.backgroundColor=new Color(.04f,.055f,.07f);
            var go=new GameObject("Presentation Camera");go.transform.SetParent(root,false);go.tag="MainCamera";
            var c=go.AddComponent<Camera>();c.transform.position=new Vector3(14,10,-16);c.transform.LookAt(new Vector3(0,1.5f,2));c.fieldOfView=49;c.nearClipPlane=.08f;c.farClipPlane=100;c.backgroundColor=new Color(.65f,.7f,.74f);c.clearFlags=CameraClearFlags.SolidColor;
            c.rect=new Rect(0,0,.76f,1);
            go.AddComponent<AudioListener>();d.presentationCamera=c;
            var top=new GameObject("Inspection feed camera");top.transform.SetParent(root,false);
            var cam=top.AddComponent<Camera>();cam.transform.position=new Vector3(0,2.25f,0);cam.transform.rotation=Quaternion.Euler(90,0,90);
            cam.orthographic=true;cam.orthographicSize=.77f;cam.nearClipPlane=.03f;cam.farClipPlane=2;cam.depth=-2;
            d.inspectionCamera=cam;
        }
    }
}
