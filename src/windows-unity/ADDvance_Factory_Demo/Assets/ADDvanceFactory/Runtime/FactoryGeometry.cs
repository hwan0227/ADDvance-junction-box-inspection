using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;

namespace ADDvance
{
    public static partial class FactoryGeometry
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
            m.enableInstancing=true;Materials.Add(m);return m;
        }
        static GameObject Box(string name,Vector3 pos,Vector3 size,Material material,Transform parent=null,float bevel=0)
        {
            GameObject o;
            bevel=Mathf.Min(bevel,Mathf.Min(size.x,Mathf.Min(size.y,size.z))*.49f);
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
                Vector3 w=Vector3.Cross(normal,u);int start=v.Count; const int steps=3;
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
        static TextMesh Text(string content,Vector3 pos,float size,Color color,Transform parent=null,Vector3? rotation=null)
        {
            var o=new GameObject("Label "+content);o.transform.SetParent(parent?parent:root,false);o.transform.localPosition=pos;
            o.transform.localRotation=Quaternion.Euler(rotation??Vector3.zero);
            var t=o.AddComponent<TextMesh>();t.text=content;t.characterSize=size*.1f;t.fontSize=64;t.anchor=TextAnchor.MiddleCenter;t.color=color;return t;
        }
        static Light Lamp(string name,Vector3 pos,Color color,float intensity,LightType type=LightType.Point)
        {
            var o=new GameObject(name);o.transform.SetParent(root,false);o.transform.localPosition=pos;
            var l=o.AddComponent<Light>();l.type=type;l.color=color;l.intensity=intensity;l.range=12;return l;
        }
        public static FactoryDemo Build()
        {
            Materials.Clear();Meshes.Clear();Textures.Clear();rounded.Clear();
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
            floor=Mat("Satin concrete",new Color(.67f,.67f,.63f),.02f,.23f);
            WarehouseMaterials();
            var mainRoot=root;
            root=new GameObject("Static factory architecture").transform;root.SetParent(mainRoot,false);
            Environment();CombineMeshes(root,false);root=mainRoot;
            Conveyor(new Vector3(5,0,0),60,false);
            Conveyor(new Vector3(4,0,4),8,true);
            Conveyor(new Vector3(12,0,8),16,false);
            Conveyor(new Vector3(20,0,4),8,true);
            Conveyor(new Vector3(26,0,-3),6,true);
            Conveyor(new Vector3(30,0,-6),8,false);
            var markers=new List<Transform>();
            // Avoid thin moving stripes and subpixel aliasing in overview. Smooth belt remains.
            for(int i=0;i<84;i++){var marker=Box("Moving belt cleat",new Vector3(-24+i*.7f,1.305f,0),new Vector3(.025f,.012f,1.25f),dark);marker.SetActive(false);markers.Add(marker.transform);}
            demo.beltMarkers=markers.ToArray();
            InspectionCell(demo);
            var edgeBar=demo.scanBar;var edgeLamp=demo.resultLamp;
            root=new GameObject("VLM cell temporary frame").transform;root.SetParent(mainRoot,false);
            InspectionCell(demo);root.localPosition=new Vector3(16,0,8);
            demo.vlmScanBar=demo.scanBar;demo.vlmLamp=demo.resultLamp;
            demo.scanBar=edgeBar;demo.resultLamp=edgeLamp;
            var children=new List<Transform>();foreach(Transform child in root)children.Add(child);
            foreach(var child in children)child.SetParent(mainRoot,true);
            foreach(var child in children)foreach(var label in child.GetComponentsInChildren<TextMesh>())label.text=label.text.Replace("EDGE","VLM").Replace("CELL 01","CELL 02");
            Object.DestroyImmediate(root.gameObject);root=mainRoot;
            Text("02 / VLM RECHECK / SIM",new Vector3(16,3.5f,6.7f),.2f,new Color(1,.65f,.1f));
            Sorting(demo);Product(demo);CameraRig(demo);
            demo.controlDisplay=Text("SIM / NO LIVE AI",new Vector3(28,3.6f,20.85f),.22f,new Color(.3f,.9f,1));
            demo.passMaterial=green;demo.failMaterial=red;demo.recheckMaterial=amber;demo.idleMaterial=cyan;
            Text("SUPPLY > EDGE > DIRECT SORT / UNCERTAIN > VLM > SORT",new Vector3(0,.035f,-3),.33f,Color.white,null,new Vector3(90,0,0));
            // Existing simulation is transform driven. Decorative geometry never participates in physics.
            foreach(var collider in root.GetComponentsInChildren<Collider>(true))Object.DestroyImmediate(collider);
            return demo;
        }
        static void Environment()
        {
            Box("Factory concrete floor 80 x 55m",new Vector3(0,-.13f,0),new Vector3(80,.25f,55),floor);


            Box("Cutaway rear wall",new Vector3(0,5,27.3f),new Vector3(80,10,.3f),white);
            Box("Cutaway west wall",new Vector3(-39.8f,2,0),new Vector3(.3f,4,55),white);
            for(int x=-36;x<=36;x+=12)
            {
                Box("Structural column",new Vector3(x,5,26),new Vector3(.4f,10,.5f),steel);
                Box("Rear roof truss",new Vector3(x,9.7f,20),new Vector3(.2f,.35f,12),steel);
                Box("Cable tray",new Vector3(x,8.6f,20),new Vector3(.5f,.12f,12),dark);
                Box("Overhead industrial luminaire",new Vector3(x,8.5f,20),new Vector3(4,.12f,.5f),white);
                Box("Electric control cabinet",new Vector3(x,1.4f,25),new Vector3(1.6f,2.8f,.7f),white);
                Box("Control cabinet door",new Vector3(x,1.5f,24.63f),new Vector3(1.4f,2.4f,.04f),steel);
                Text("POWER / PLC",new Vector3(x,2,24.59f),.13f,Color.white);
            }
            Text("ADDvance / AUTOMOTIVE SMART FACTORY",new Vector3(0,7,27.1f),.7f,new Color(.1f,.23f,.3f));
            var sun=Lamp("Factory key",new Vector3(0,15,-10),new Color(1,.97f,.92f),1.25f,LightType.Directional);
            sun.transform.rotation=Quaternion.Euler(52,-28,0);sun.shadows=LightShadows.Soft;
            foreach(float x in new[]{-24f,0f,24f}){var l=Lamp("Hall fill",new Vector3(x,8,10),Color.white,10);l.range=22;}
            RenderSettings.ambientMode=AmbientMode.Trilight;RenderSettings.ambientSkyColor=new Color(.43f,.48f,.55f);
            RenderSettings.ambientEquatorColor=new Color(.29f,.32f,.36f);RenderSettings.ambientGroundColor=new Color(.14f,.16f,.18f);
            RenderSettings.fog=false;
            Zone("01 LOGISTICS / STORAGE",new Vector3(-28,0,14),new Vector3(18,0,18),blue);
            Zone("02 SUPPLY / ACTIVE",new Vector3(-20,0,0),new Vector3(15,0,6),cyan);
            Zone("03 ASSEMBLY / SCENERY",new Vector3(-1,0,18),new Vector3(32,0,12),blue);
            Zone("04 EDGE AI / SIM",new Vector3(0,0,0),new Vector3(8,0,6),cyan);
            Zone("05 VLM / SIM",new Vector3(15,0,8),new Vector3(16,0,6),amber);
            Zone("06 SORT / ACTIVE",new Vector3(29,0,-4),new Vector3(15,0,14),green);
            Zone("07 CONTROL",new Vector3(28,0,19),new Vector3(16,0,12),blue);
            Warehouse();
            for(int x=-12;x<=12;x+=6)foreach(int z in new[]{15,21})
            {
                Box("Background assembly machine",new Vector3(x,1,z),new Vector3(4,2,2.5f),white);
                Box("Machine window",new Vector3(x,1.7f,z-1.26f),new Vector3(3,1.2f,.04f),dark);
                Box("Machine head",new Vector3(x,2.7f,z),new Vector3(2,.9f,1.6f),blue);
                foreach(float dx in new[]{-1.6f,1.6f})Box("Machine door frame",new Vector3(x+dx,1.7f,z-1.3f),new Vector3(.07f,1.3f,.07f),steel);
                Box("Machine door seam",new Vector3(x,1.7f,z-1.3f),new Vector3(.045f,1.3f,.06f),steel);
                Box("Machine door handle",new Vector3(x+.16f,1.6f,z-1.36f),new Vector3(.045f,.35f,.05f),white);
                Box("Machine HMI bezel",new Vector3(x+1.75f,1.55f,z-1.3f),new Vector3(.33f,.6f,.09f),dark);
                Box("Machine HMI display",new Vector3(x+1.75f,1.65f,z-1.355f),new Vector3(.26f,.28f,.014f),blue);
                Box("Machine E-stop",new Vector3(x+1.75f,1.32f,z-1.36f),new Vector3(.09f,.09f,.04f),red);
                for(int slot=0;slot<5;slot++)Box("Machine cooling louvre",new Vector3(x-1.1f,.4f+slot*.08f,z-1.28f),new Vector3(.8f,.025f,.025f),dark);
                Text("ASSEMBLY / SCENERY",new Vector3(x,1,z-1.31f),.17f,Color.white);
            }
            Box("Automatic infeed magazine",new Vector3(-25,2,1.9f),new Vector3(2,4,2),white);
            for(int i=0;i<5;i++)Box("Infeed pallet stack",new Vector3(-25,1.1f+i*.35f,.6f),new Vector3(1.4f,.12f,1),steel);
            for(int x=-10;x<=18;x+=2)FenceBay(x,12);
            for(int x=-36;x<=36;x+=3)Box("Pedestrian route",new Vector3(x,.015f,-12),new Vector3(1.7f,.01f,.12f),yellow);
            Box("Control desk",new Vector3(28,1,18),new Vector3(10,2,1.8f),white);
            for(int i=0;i<3;i++)
            {
                Box("Control wall screen",new Vector3(24+i*4,3.6f,21),new Vector3(3.7f,2.3f,.2f),dark);
                if(i!=1)Text("ADDvance / SIM\nEDGE > VLM > SORT",new Vector3(24+i*4,3.6f,20.88f),.2f,new Color(.3f,.9f,1));
            }
        }
        static void Zone(string label,Vector3 center,Vector3 size,Material mat)
        {
            foreach(float z in new[]{-size.z/2,size.z/2})Box("Zone boundary",center+new Vector3(0,.013f,z),new Vector3(size.x,.01f,.08f),mat);
            Text(label,center+new Vector3(0,.035f,-size.z/2+.7f),.3f,Color.white,null,new Vector3(90,0,0));
        }
        static void FenceBay(float x,float z)
        {
            Box("Safety fence post",new Vector3(x,.85f,z),new Vector3(.065f,1.7f,.065f),yellow);
            foreach(float y in new[]{.2f,1.65f})Box("Fence frame",new Vector3(x+1,y,z),new Vector3(2,.045f,.045f),dark);
            for(int i=1;i<7;i++)Box("Fence vertical wire",new Vector3(x+i*.3f,.92f,z),new Vector3(.018f,1.4f,.018f),steel);
            for(int i=1;i<7;i++)Box("Fence horizontal wire",new Vector3(x+1,.2f+i*.2f,z),new Vector3(2,.018f,.018f),steel);
        }
        static void Conveyor(Vector3 pos,float length,bool branch)
        {
            var group=new GameObject(branch?"Reject spur conveyor":"Main assembly conveyor").transform;group.SetParent(root,false);group.localPosition=pos;
            if(branch)group.localRotation=Quaternion.Euler(0,90,0);
            Box("Textured belt",new Vector3(0,1.24f-(branch?.006f:pos.z!=0?.003f:0),0),new Vector3(length,.1f,1.3f),belt,group,.035f);
            foreach(float z in new[]{-.77f,.77f})
            {
                Box("Aluminium side extrusion",new Vector3(0,1.12f,z),new Vector3(length,.24f,.13f),steel,group,.025f);
                if(!branch&&pos.z==0&&length>50)
                {
                    // Openings at the review split, merge and reject transfer.
                    float[] ends={-25,3,5,19,21,25,27,35};
                    for(int j=0;j<ends.Length;j+=2)Box("Junction guide rail",new Vector3((ends[j]+ends[j+1])*.5f-pos.x,1.42f,z),new Vector3(ends[j+1]-ends[j],.07f,.045f),white,group);
                }
                else Box("Guide rail",new Vector3(0,1.42f,z),new Vector3(Mathf.Max(.2f,length-1.8f),.07f,.045f),white,group);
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
            Box("Reject actuator",new Vector3(26,1.4f,1.8f),new Vector3(1.4f,.5f,.9f),blue);
            d.pusher=Box("Moving reject paddle",new Vector3(26,1.48f,1.18f),new Vector3(1.1f,.3f,.12f),yellow).transform;
            foreach(float z in new[]{0f,-6f})
            {
                var mat=z==0?green:red;
                Box(z==0?"PASS BIN":"FAIL BIN",new Vector3(35,.6f,z),new Vector3(2,1.2f,2),mat);
                Box("Bin opening",new Vector3(35,1.21f,z),new Vector3(1.7f,.02f,1.7f),dark);
                Text(z==0?"PASS BIN":"FAIL BIN",new Vector3(35,2,z+.9f),.24f,z==0?Color.green:Color.red);
            }
        }
        static void Product(FactoryDemo d) { BuildMixedProducts(d); }
        // Explicitly separate geometry from simulated inspection truth. Same pallet footprint
        // keeps the existing transport graph valid for both product sizes.
        public static void BuildMixedProducts(FactoryDemo d)
        {
            if(d.productTemplate)d.productTemplate.gameObject.SetActive(false);
            var plastic=Mat("JB housing",new Color(.075f,.08f,.09f),.05f,.24f);
            var cavity=Mat("JB cavity",new Color(.025f,.028f,.035f),0,.15f);
            var metal=Mat("JB contact",new Color(.66f,.68f,.6f),.55f,.35f);
            var pallet=Mat("JB pallet",new Color(.26f,.3f,.34f),.2f,.28f);
            var terminal=Mat("JB blue terminal",new Color(.025f,.28f,.65f),.05f,.35f);
            d.fuseMaterials=new[]{Mat("JB orange",new Color(.95f,.30f,.035f)),Mat("JB red",new Color(.78f,.035f,.035f)),Mat("JB pink",new Color(.92f,.23f,.46f)),Mat("JB yellow",new Color(.94f,.72f,.035f)),Mat("JB blue",new Color(.025f,.30f,.88f))};
            d.productTemplate=MixedProduct(d.transform,4,plastic,cavity,metal,pallet,terminal,d.fuseMaterials);
            d.productTemplate6=MixedProduct(d.transform,6,plastic,cavity,metal,pallet,terminal,d.fuseMaterials);
        }
        static Transform MixedProduct(Transform parent,int count,Material plastic,Material cavity,Material metal,Material pallet,Material terminal,Material[] colors)
        {
            var p=new GameObject("JB_"+count+"_slot_master").transform;p.SetParent(parent,false);
            float width=count==4?.78f:1.12f;
            Box("Pallet",new Vector3(0,-.015f,0),new Vector3(1.38f,.06f,1.07f),pallet,p,.02f);
            Box("Housing base",new Vector3(0,.12f,0),new Vector3(width,.22f,.76f),plastic,p,.025f);
            Box("Component deck",new Vector3(0,.24f,0),new Vector3(width-.08f,.035f,.66f),cavity,p);
            foreach(float z in new[]{-.355f,.355f})Box("Housing rim",new Vector3(0,.29f,z),new Vector3(width,.12f,.045f),plastic,p);
            foreach(float x in new[]{-width/2+.025f,width/2-.025f})Box("Housing rim",new Vector3(x,.29f,0),new Vector3(.05f,.12f,.67f),plastic,p);
            for(int i=0;i<count;i++)
            {
                float x=(i-(count-1)*.5f)*.168f;
                Box("Socket_"+i,new Vector3(x,.278f,-.115f),new Vector3(.145f,.04f,.23f),plastic,p);
                foreach(float dx in new[]{-.036f,.036f})Box("Socket contact",new Vector3(x+dx,.302f,-.115f),new Vector3(.025f,.012f,.08f),metal,p);
                var f=new GameObject("Fuse_"+i).transform;f.SetParent(p,false);f.localPosition=new Vector3(x,.31f,-.115f);
                foreach(float dx in new[]{-.036f,.036f})Box("Fuse blade",new Vector3(dx,.025f,0),new Vector3(.018f,.07f,.065f),metal,f);
                Box("Fuse body",new Vector3(0,.09f,0),new Vector3(.126f,.12f,.19f),colors[i%2],f,.012f);
                Box("Fuse test point",new Vector3(0,.154f,0),new Vector3(.05f,.008f,.035f),metal,f);
            }
            for(int i=0;i<8;i++)
            {
                float x=(i-3.5f)*(width-.12f)/8f;
                Box("Terminal_"+i,new Vector3(x,.30f,.17f),new Vector3((width-.12f)/8f*.80f,.10f,.16f),terminal,p,.006f);
                Box("Terminal contact",new Vector3(x,.354f,.17f),new Vector3(.035f,.008f,.065f),metal,p);
            }
            foreach(var c in p.GetComponentsInChildren<Collider>(true)){c.enabled=false;if(Application.isPlaying)Object.Destroy(c);else Object.DestroyImmediate(c);}
            p.gameObject.SetActive(false);return p;
        }
        // Product bodies share a small set of combined meshes; Fuse_5 remains
        // independent so the deterministic fault is still physically visible.
        // Architecture is combined per 12m sector to retain distance culling.
        static void CombineMeshes(Transform parent,bool product)
        {
            var groups=new Dictionary<string,List<MeshFilter>>();
            var fuse=product?parent.Find("Fuse_5"):null;
            foreach(var filter in parent.GetComponentsInChildren<MeshFilter>(true))
            {
                if(fuse&&filter.transform.IsChildOf(fuse))continue;
                var renderer=filter.GetComponent<MeshRenderer>();if(!renderer||!filter.sharedMesh)continue;
                var pos=filter.transform.position;
                string key=renderer.sharedMaterial.name+"/"+(product?"body":Mathf.FloorToInt(pos.x/12)+"/"+Mathf.FloorToInt(pos.z/12));
                if(!groups.TryGetValue(key,out var list)){list=new List<MeshFilter>();groups.Add(key,list);}list.Add(filter);
            }
            foreach(var list in groups.Values)
            {
                var material=list[0].GetComponent<MeshRenderer>().sharedMaterial;
                var combines=new CombineInstance[list.Count];
                for(int i=0;i<list.Count;i++)combines[i]=new CombineInstance{mesh=list[i].sharedMesh,transform=parent.worldToLocalMatrix*list[i].transform.localToWorldMatrix};
                var mesh=new Mesh{name=product?"Pooled product body":"Factory sector",indexFormat=IndexFormat.UInt32};mesh.CombineMeshes(combines,true,true);Meshes.Add(mesh);
                var go=new GameObject(mesh.name);go.transform.SetParent(parent,false);go.AddComponent<MeshFilter>().sharedMesh=mesh;go.AddComponent<MeshRenderer>().sharedMaterial=material;
                foreach(var filter in list){Object.DestroyImmediate(filter.GetComponent<MeshRenderer>());Object.DestroyImmediate(filter);}
            }
        }
        internal static readonly Vector3 OverviewEye = new Vector3(58, 51, -66);
        internal static readonly Vector3 OverviewTarget = new Vector3(0, 2, -1);

        static void CameraRig(FactoryDemo d)
        {
            // Clear the complete output, including pillarbox gutters outside the fitted dashboard.
            var background=new GameObject("Dashboard background camera");background.transform.SetParent(root,false);
            var clear=background.AddComponent<Camera>();clear.cullingMask=0;clear.depth=-100;
            clear.clearFlags=CameraClearFlags.SolidColor;clear.backgroundColor=new Color(.04f,.055f,.07f);
            var go=new GameObject("Presentation Camera");go.transform.SetParent(root,false);go.tag="MainCamera";
            var c=go.AddComponent<Camera>();c.transform.position=OverviewEye;c.transform.LookAt(OverviewTarget);c.fieldOfView=49;c.nearClipPlane=.25f;c.farClipPlane=150;c.backgroundColor=new Color(.18f,.22f,.27f);c.clearFlags=CameraClearFlags.SolidColor;
            go.AddComponent<AudioListener>();d.presentationCamera=c;
            var top=new GameObject("Inspection feed camera");top.transform.SetParent(root,false);
            var cam=top.AddComponent<Camera>();cam.transform.position=new Vector3(0,2.25f,0);cam.transform.rotation=Quaternion.Euler(90,0,90);
            cam.orthographic=true;cam.orthographicSize=.77f;cam.nearClipPlane=.03f;cam.farClipPlane=2;cam.depth=-2;
            cam.enabled=false;
            d.inspectionCamera=cam;
            var second=new GameObject("VLM feed camera");second.transform.SetParent(root,false);
            second.transform.position=new Vector3(16,2.25f,8);second.transform.rotation=cam.transform.rotation;
            var vc=second.AddComponent<Camera>();vc.orthographic=true;vc.orthographicSize=.77f;vc.nearClipPlane=.03f;vc.farClipPlane=2;vc.depth=-2;vc.enabled=false;d.vlmCamera=vc;
        }
    }
}
