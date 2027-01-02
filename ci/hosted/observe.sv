// Read-only. The UO0 path opens when enable and reset are released at tick 12.
`timescale 1ps/1ps
module observe;
  `define FF cold.chip._39449_
  integer i;
  initial for (i=0; i<14; i=i+1) begin
    @(posedge cold.clk);
    #1000;
    if (i==0 || i>=11)
      $display("tick=%0d CK,D,RB=%b%b%b delayed=%b%b%b Q=%b pass=%b UO0=%b",
               i, `FF.CLK, `FF.D, `FF.RESET_B, `FF.delayed_CLK, `FF.delayed_D,
               `FF.delayed_RESET_B, `FF.Q, cold.chip.net4011, cold.uo_out[0]);
  end
  `undef FF
endmodule
