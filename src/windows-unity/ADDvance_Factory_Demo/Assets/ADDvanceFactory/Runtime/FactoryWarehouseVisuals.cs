using System.Collections.Generic;
using UnityEngine;

namespace ADDvance
{
    public static partial class FactoryGeometry
    {
        public static readonly List<Texture2D> Textures=new List<Texture2D>();
        static Material cardboard,wood,wrapped,rackFrame,rackBeam,concreteSeam;
        static Texture2D Surface(string name,Color baseColor,int kind)
        {
            const int n=256;var tex=new Texture2D(n,n,TextureFormat.RGB24,true){name=name,wrapMode=TextureWrapMode.Repeat,filterMode=FilterMode.Trilinear,anisoLevel=8};
            var pixels=new Color[n*n];var random=new System.Random(731+kind);
            for(int y=0;y<n;y++)for(int x=0;x<n;x++)
            {
                float grain=(float)random.NextDouble()*.065f-.0325f;
                float detail=kind==1?Mathf.Sin(y*.43f+Mathf.Sin(x*.04f))*0.05f:kind==2?(y%24<2?.07f:0):0;
                // Texture-space seams mipmap cleanly; thin world-space seam geometry shimmered.
                float seam=kind==0&&(x<2||y<2)?-.055f:0;
                pixels[y*n+x]=baseColor+new Color(grain+detail+seam,grain+detail+seam,grain+detail+seam,0);
            }
            tex.SetPixels(pixels);tex.Apply(true,false);Textures.Add(tex);return tex;
        }
        static void WarehouseMaterials()
        {
            floor.mainTexture=Surface("Concrete aggregate / mipmapped",new Color(.78f,.77f,.73f),0);floor.mainTextureScale=new Vector2(20,14);
            cardboard=Mat("Kraft corrugated cartons",new Color(.71f,.54f,.34f),0,.18f);cardboard.mainTexture=Surface("Carton paper fibre",new Color(.92f,.89f,.83f),3);
            wood=Mat("Timber pallet slats",new Color(.6f,.43f,.26f),0,.22f);wood.mainTexture=Surface("Timber grain",new Color(.85f,.78f,.66f),1);
            wrapped=Mat("Pallet stretch wrap",new Color(.67f,.73f,.76f),.15f,.67f);wrapped.mainTexture=Surface("Stretch film bands",new Color(.87f,.91f,.93f),2);
            rackFrame=Mat("Warehouse rack charcoal",new Color(.12f,.17f,.2f),.6f,.48f);
            rackBeam=Mat("Rack beam orange",new Color(.91f,.37f,.06f),.25f,.38f);
            concreteSeam=Mat("Aisle epoxy slate",new Color(.21f,.27f,.29f),0,.35f);
        }
        static void PalletLoad(Vector3 pos,int variant)
        {
            for(int i=0;i<5;i++)Box("Timber pallet top slat",pos+new Vector3(-.5f+i*.25f,.15f,0),new Vector3(.21f,.08f,1.55f),wood);
            foreach(float x in new[]{-.45f,0,.45f})Box("Pallet bearer",pos+new Vector3(x,.05f,0),new Vector3(.16f,.16f,1.5f),wood);
            if(variant%3==0)
            {
                Box("Wrapped shipment",pos+new Vector3(0,.7f,0),new Vector3(1.12f,1,1.35f),wrapped);
                Box("Shipping label",pos+new Vector3(.23f,.76f,-.681f),new Vector3(.28f,.22f,.012f),white);
                Box("Load strap",pos+new Vector3(-.25f,.7f,-.69f),new Vector3(.045f,1,.012f),dark);
            }
            else for(int level=0;level<2;level++)for(int j=0;j<2;j++)
            {
                var c=pos+new Vector3(j==0?-.29f:.29f,.45f+level*.49f,0);
                Box("Corrugated shipping carton",c,new Vector3(.54f,.47f,1.3f),cardboard);
                Box("Packing tape",c+new Vector3(0,.24f,0),new Vector3(.075f,.012f,1.3f),wood);
                Box("Carton label",c+new Vector3(.1f,0,-.656f),new Vector3(.2f,.14f,.008f),white);
                for(int b=0;b<4;b++)Box("Carton barcode",c+new Vector3(.035f+b*.032f,0,-.662f),new Vector3(b%2==0?.018f:.009f,.085f,.006f),dark);
            }
        }
        static void Warehouse()
        {
            // Dense five-bay rows with real aisles, not a uniform block of coloured cubes.
            foreach(float x in new[]{-34f,-27f,-20f})for(int bay=0;bay<5;bay++)
            {
                float z=4.5f+bay*4.5f;
                foreach(float dx in new[]{-1.45f,1.45f})foreach(float dz in new[]{-2.1f,2.1f})
                {
                    Box("Perforated rack upright",new Vector3(x+dx,3.5f,z+dz),new Vector3(.13f,7,.13f),rackFrame);
                    Box("Rack anchor foot",new Vector3(x+dx,.08f,z+dz),new Vector3(.33f,.12f,.33f),yellow);
                }
                for(int level=0;level<4;level++)
                {
                    float y=.25f+level*1.7f;
                    foreach(float dx in new[]{-1.4f,1.4f})Box("Rack load beam",new Vector3(x+dx,y,z),new Vector3(.13f,.17f,4.3f),rackBeam);
                    Box("Rack shelf decking",new Vector3(x,y-.04f,z),new Vector3(2.8f,.06f,4.2f),steel);
                    for(int load=0;load<2;load++)PalletLoad(new Vector3(x,y+.05f,z-1.03f+load*2.05f),bay+level+load);
                }
                foreach(float dz in new[]{-1.85f,1.85f})
                {
                    var brace=Box("Rack diagonal brace",new Vector3(x,3.5f,z+dz),new Vector3(3,.055f,.055f),rackFrame);
                    brace.transform.rotation=Quaternion.Euler(0,0,dz<0?35:-35);
                }
            }
            foreach(float x in new[]{-34f,-29f,-24f,-19f})foreach(float z in new[]{-21f,-16f})
            {
                Box("Staging pallet bay",new Vector3(x,.012f,z),new Vector3(3.5f,.012f,3),concreteSeam);
                PalletLoad(new Vector3(x,.02f,z),Mathf.Abs((int)x));
                PalletLoad(new Vector3(x+1.5f,.02f,z),1);
            }
            foreach(float z in new[]{-11f,-24f})Box("Logistics aisle line",new Vector3(-26,.025f,z),new Vector3(24,.015f,.12f),yellow);
            Text("MATERIALS / LOGISTICS",new Vector3(-26,.045f,-10),.43f,Color.white,null,new Vector3(90,0,0));
            Forklift(new Vector3(-31,0,-7));
        }
        static void Forklift(Vector3 pos)
        {
            var saved=root;root=new GameObject("Forklift / scenery").transform;root.SetParent(saved,false);root.localPosition=pos;
            Box("Forklift counterweight",new Vector3(0,.7f,.75f),new Vector3(1.8f,1.15f,1.2f),white,null,.12f);
            Box("Forklift chassis",new Vector3(0,.55f,0),new Vector3(1.7f,.6f,2.6f),yellow);
            foreach(float x in new[]{-.87f,.87f})foreach(float z in new[]{-.8f,.85f})Cylinder("Rubber tyre",new Vector3(x,.4f,z),new Vector3(.75f,.17f,.75f),dark,null,true).transform.rotation=Quaternion.Euler(0,0,90);
            foreach(float x in new[]{-.7f,.7f})foreach(float z in new[]{-.65f,.65f})Box("Cab upright",new Vector3(x,1.65f,z),new Vector3(.08f,2,.08f),rackFrame);
            Box("Cab safety roof",new Vector3(0,2.7f,0),new Vector3(1.65f,.12f,1.7f),rackFrame);
            Box("Driver seat",new Vector3(0,1.2f,.3f),new Vector3(.7f,.17f,.65f),dark);
            Box("Seat backrest",new Vector3(0,1.5f,.6f),new Vector3(.7f,.7f,.15f),dark);
            foreach(float x in new[]{-.55f,.55f})
            {
                Box("Lift mast",new Vector3(x,1.8f,-1.25f),new Vector3(.16f,3.5f,.2f),rackFrame);
                Box("Fork tine",new Vector3(x,.2f,-2.1f),new Vector3(.17f,.09f,1.7f),steel);
            }
            Text("LOGISTICS / SCENERY",new Vector3(0,1.1f,1.37f),.11f,Color.black,null,new Vector3(0,180,0));
            root=saved;
        }
    }
}
