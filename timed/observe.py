"""Add physical port delays and transition recording to the frozen falling-edge bench."""

def instrument(bench,ports):
    obs='''
        wire [7:0] dev_uo_out, dev_uio_out, dev_uio_oe;
        tt_um_ianchan2_proto chip(.uo_out(dev_uo_out),.uio_out(dev_uio_out),.uio_oe(dev_uio_oe),.*);
        `include "bind.vh"
        integer edgefile, latefile, cycle=-1;
        time lastclk;
        initial edgefile=$fopen("edges.txt","w");
        initial latefile=$fopen("late.hex","w");
        always @(posedge clk) begin
            lastclk=$time; cycle=cycle+1;
            #(hz==90 ? 11000 : 16550);
            $fdisplay(latefile,"%06x",{uo_out,uio_oe,uio_out});
        end
        always @(outside or uio_oe) if(cycle>10 && (uio_oe & ~outside)!=0) $fatal(1,"dual drive at %0t",$time);
        always @(chip.wire7844.X) if(cycle<6) $display("clock cell output %0t %b",$time,chip.wire7844.X);
        always @(chip.wire7844.del_A) if(cycle<6) $display("clock cell input %0t %b",$time,chip.wire7844.del_A);
        always @(clk) if(cycle<6) $display("clock source %0t %b",$time,clk);
        always @(uo_out or uio_oe or uio_out) if(cycle>10)
            $fdisplay(edgefile,"%0d %0d %06x",cycle,$time-lastclk,{uo_out,uio_oe,uio_out});
    '''
    for k,(r,f) in ports.items():obs+=f'    assign #({r},{f}) {k}=dev_{k};\n'
    for j,inst in enumerate([f'bank[{i}].program_store' for i in range(6)]+['trace.events']):
        scope='chip.\\'+inst+' '
        obs+=f"""
        integer probes{j}=0;
        time mem{j};
        always @(posedge {scope}.del_A_CLK) mem{j}=$time;
        always @({scope}.A_DOUT) if (cycle>12 && probes{j}<4) begin
            $display("memory {j} tick %0d delta %0d",cycle,$time-mem{j});
            probes{j}=probes{j}+1;
        end
    """
    assert bench.count('        $finish;')==1 and bench.count('    tt_um_ianchan2_proto chip(.*);')==1
    bench=bench.replace('        $finish;', '        #(hz==90 ? 5500 : 8300); $finish;')
    # Icarus requires the integer clock rate declaration before a delay expression.
    declaration = next(line for line in bench.splitlines() if 'hz=0' in line)
    return bench.replace(declaration,'').replace('    tt_um_ianchan2_proto chip(.*);',declaration+'\n'+obs)
