using System;
using System.Collections.Generic;

namespace ADDvance
{
    // Deterministic transport graph. Each moving pallet reserves BOTH ends of its
    // segment; merges therefore cannot overlap or overtake. No Unity/physics dependency.
    public sealed class FactoryFlow
    {
        public sealed class Node
        {
            public readonly float X,Z;
            public Node Next, Review, Reject;
            public Unit Owner;
            public Node(float x,float z) { X=x;Z=z; }
        }
        public sealed class Unit
        {
            public int Id,SlotCount,Profile,FaultSlot,FaultKind; // 0 none, 1 missing, 2 wrong colour, 3 raised
            public bool Defective,Uncertain,VlmPolicy,Reviewed,FinalFail,Decided,EdgeDone;
            public Node At,To;
            public float Progress,Timer;
            public string Edge="PENDING",Vlm="—",State="INFEED";
            public float X => At.X+(To==null?0:(To.X-At.X)*Progress);
            public float Z => At.Z+(To==null?0:(To.Z-At.Z)*Progress);
        }
        public readonly List<Node> Nodes=new List<Node>();
        public readonly List<Unit> Units=new List<Unit>();
        public Node Entry,EdgeStation,VlmStation,Split,Sorter;
        public bool Running,UseVlm=true;
        public float Speed=2.6f,FeedInterval=1.8f,Clock;
        public int MaxActive=24,FeedLimit=0;
        public int Fed4,Fed6,Pass4,Fail4,Pass6,Fail6;
        public int Sequence,EdgeCompleted,Inspected,Failed,Rechecked,Rescued,SortedPass,SortedFail,PeakActive;
        public event Action<Unit> Decision;
        float feedTimer;
        Node Add(float x,float z) {var n=new Node(x,z);Nodes.Add(n);return n;}
        public FactoryFlow()
        {
            Node previous=null;
            for(int x=-24;x<=34;x+=2)
            {
                var n=Add(x,0);if(previous!=null)previous.Next=n;else Entry=n;
                if(x==0)EdgeStation=n;if(x==4)Split=n;if(x==26)Sorter=n;previous=n;
            }
            previous=Split;
            for(int z=2;z<=8;z+=2){var n=Add(4,z);if(previous==Split)previous.Review=n;else previous.Next=n;previous=n;}
            for(int x=6;x<=20;x+=2){var n=Add(x,8);previous.Next=n;previous=n;if(x==16)VlmStation=n;}
            for(int z=6;z>=2;z-=2){var n=Add(20,z);previous.Next=n;previous=n;}
            previous.Next=Nodes.Find(n=>n.X==20&&n.Z==0);
            previous=Sorter;
            for(int z=-2;z>=-6;z-=2){var n=Add(26,z);if(previous==Sorter)previous.Reject=n;else previous.Next=n;previous=n;}
            for(int x=28;x<=34;x+=2){var n=Add(x,-6);previous.Next=n;previous=n;}
        }
        public int QueueAt(bool vlm)
        {
            int count=0;foreach(var u in Units)
                if(u.To==null&&(vlm?u.EdgeDone&&u.Uncertain&&u.VlmPolicy&&!u.Reviewed:!u.EdgeDone)&&u.At!=(vlm?VlmStation:EdgeStation))count++;
            return count;
        }
        public Unit Occupant(bool vlm)
        {
            var n=vlm?VlmStation:EdgeStation;
            return n.Owner!=null&&n.Owner.At==n&&n.Owner.To==null?n.Owner:null;
        }
        public void Reset()
        {
            Running=false;Units.Clear();foreach(var n in Nodes)n.Owner=null;
            Fed4=Fed6=Pass4=Fail4=Pass6=Fail6=0;
            Clock=feedTimer=0;Sequence=EdgeCompleted=Inspected=Failed=Rechecked=Rescued=SortedPass=SortedFail=PeakActive=0;
        }
        public void Advance(float dt)
        {
            if(!Running||dt<=0||float.IsNaN(dt)||float.IsInfinity(dt))return;
            // Bound substeps even when the editor/validation submits a large interval.
            while(dt>0){float step=Math.Min(.025f,dt);Tick(step);dt-=step;}
        }
        void Tick(float dt)
        {
            Clock+=dt;feedTimer-=dt;
            if(feedTimer<=0&&Entry.Owner==null&&Units.Count<MaxActive&&(FeedLimit<=0||Sequence<FeedLimit))
            {
                int sample=Sequence%10;
                var u=new Unit{Id=++Sequence,At=Entry,Defective=sample==1||sample==6||sample==8,Uncertain=sample==2||sample==6,VlmPolicy=UseVlm};
                u.SlotCount=(u.Id+(u.Id-1)/10)%2==1?4:6;u.Profile=((u.Id-1)/2)%3;
                u.FaultSlot=(u.Id/2)%u.SlotCount;u.FaultKind=u.Defective?(sample==1?1:sample==6?2:3):0;
                if(u.SlotCount==4)Fed4++;else Fed6++;
                Entry.Owner=u;Units.Add(u);feedTimer=Math.Max(.1f,FeedInterval);PeakActive=Math.Max(PeakActive,Units.Count);
            }
            for(int i=Units.Count-1;i>=0;i--)
            {
                var u=Units[i];
                if(u.To!=null)
                {
                    u.Progress+=Math.Max(.1f,Speed)*dt/2;
                    if(u.Progress>=1){u.At.Owner=null;u.At=u.To;u.To=null;u.Progress=0;u.Timer=0;}
                    continue;
                }
                if(u.At==EdgeStation&&!u.EdgeDone)
                {
                    u.State="EDGE SCAN / SIM";u.Timer+=dt;if(u.Timer<2.05f)continue;
                    u.EdgeDone=true;EdgeCompleted++;u.Edge=u.Uncertain?"UNCERTAIN":u.Defective?"FAIL":"PASS";
                    if(!u.Uncertain||!u.VlmPolicy)Decide(u,u.Uncertain||u.Defective);
                    u.State=u.Uncertain&&u.VlmPolicy?"TO VLM":"DIRECT SORT";
                }
                if(u.At==VlmStation&&!u.Reviewed)
                {
                    if(u.Timer==0)Rechecked++;
                    u.State="VLM SCAN / SIM";u.Timer+=dt;if(u.Timer<2.2f)continue;
                    u.Reviewed=true;u.Vlm=u.Defective?"FAIL":"PASS";if(!u.Defective)Rescued++;
                    Decide(u,u.Defective);u.State="VLM TO SORT";
                }
                var next=u.At==Split&&u.Uncertain&&u.VlmPolicy?u.At.Review:u.At==Sorter&&u.FinalFail?u.At.Reject:u.At.Next;
                if(next==null)
                {
                    if(u.FinalFail){SortedFail++;if(u.SlotCount==4)Fail4++;else Fail6++;}
                    else {SortedPass++;if(u.SlotCount==4)Pass4++;else Pass6++;}
                    u.At.Owner=null;Units.RemoveAt(i);continue;
                }
                if(next.Owner==null){next.Owner=u;u.To=next;u.Progress=0;}
            }
        }
        void Decide(Unit u,bool fail)
        {
            if(u.Decided)throw new InvalidOperationException("Duplicate decision");
            u.Decided=true;u.FinalFail=fail;Inspected++;if(fail)Failed++;Decision?.Invoke(u);
        }
        public void Validate()
        {
            if(Fed4+Fed6!=Sequence||Pass4+Pass6!=SortedPass||Fail4+Fail6!=SortedFail)throw new InvalidOperationException("Mixed product counters");
            if(Sequence!=Units.Count+SortedPass+SortedFail||Failed>Inspected||Inspected>EdgeCompleted||EdgeCompleted>Sequence||Units.Count>MaxActive)
                throw new InvalidOperationException("Counter/capacity invariant");
            foreach(var u in Units)
            {
                if(u.At.Owner!=u||(u.To!=null&&u.To.Owner!=u))throw new InvalidOperationException("Lost segment reservation");
                if(u.Reviewed&&(!u.Uncertain||!u.VlmPolicy))throw new InvalidOperationException("Non-selective VLM");
                foreach(var v in Units)if(u.Id<v.Id&&Math.Abs(u.X-v.X)<1.39f&&Math.Abs(u.Z-v.Z)<1.09f)
                    throw new InvalidOperationException("Pallet overlap "+u.Id+" / "+v.Id);
            }
        }
    }
}
