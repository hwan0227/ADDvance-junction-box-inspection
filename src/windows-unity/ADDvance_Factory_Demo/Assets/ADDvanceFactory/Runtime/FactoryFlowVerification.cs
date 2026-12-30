using System;

namespace ADDvance
{
    public static class FactoryFlowVerification
    {
        static void Need(bool yes,string message){if(!yes)throw new Exception("Factory flow: "+message);}
        public static string Run()
        {
            foreach(bool vlm in new[]{true,false})
            {
                var f=new FactoryFlow{UseVlm=vlm,FeedLimit=10,Running=true};
                f.Decision+=u=>Need(u.Uncertain&&u.VlmPolicy?u.At==f.VlmStation&&u.Reviewed:u.At==f.EdgeStation&&!u.Reviewed,"decision at physical station");
                for(int i=0;i<16000&&f.SortedPass+f.SortedFail<10;i++){f.Advance(.05f);f.Validate();}
                Need(f.Sequence==10&&f.EdgeCompleted==10&&f.Inspected==10&&f.Units.Count==0,"10 samples drain");
                Need(f.SortedPass==(vlm?7:6)&&f.SortedFail==(vlm?3:4)&&f.Rechecked==(vlm?2:0)&&f.Rescued==(vlm?1:0),"sample policy "+vlm);
                Need(f.PeakActive>2,"concurrent products");
                Need(f.Fed4==5&&f.Fed6==5&&f.Pass4+f.Fail4==5&&f.Pass6+f.Fail6==5,"mixed sizes routed");
            }
            var line=new FactoryFlow{FeedInterval=.1f,MaxActive=12,Running=true};
            bool concurrent=false,queued=false;
            for(int i=0;i<72000;i++)
            {
                if(i%500==0)line.UseVlm=!line.UseVlm;
                line.Advance(.05f);line.Validate();
                concurrent|=line.Occupant(true)!=null&&line.Occupant(false)!=null;
                queued|=line.QueueAt(false)>0;
            }
            Need(line.Clock>3590&&line.SortedPass+line.SortedFail>500,"one simulated hour continues");
            Need(concurrent&&queued,"independent occupied stations and queues");
            line.Running=false;float clock=line.Clock;
            float x=line.Units[0].X,z=line.Units[0].Z,timer=line.Units[0].Timer;
            line.Advance(10);Need(line.Clock==clock&&Math.Abs(line.Units[0].X-x)<.00001f&&Math.Abs(line.Units[0].Z-z)<.00001f&&line.Units[0].Timer==timer,"pause freezes movement/timers");
            line.FeedLimit=line.Sequence;line.Running=true;
            for(int i=0;i<20000&&line.Units.Count>0;i++){line.Advance(.05f);line.Validate();}
            Need(line.Units.Count==0&&line.Inspected==line.Sequence&&line.SortedPass+line.SortedFail==line.Sequence,"all queues drain, one decision per product");
            line.Reset();line.Validate();Need(line.Sequence==0&&line.Clock==0&&!line.Running,"reset");
            return "PASS: ON 7/3, 2 reviews, 1 rescue; OFF 6/4, 0 reviews; concurrency, overlap/reservations, mixed policy, saturated queues, 3600 simulated seconds, full drain, pause/reset. Not a rendered performance test.";
        }
    }
}
