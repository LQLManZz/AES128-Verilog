// Self-checking TB of aes_gcm_soc_wrapper (Verilator 5: verilator --binary --timing --top-module tb_soc ...).
`timescale 1ns/1ps
module tb_soc;
  logic ACLK=0, ARESETN=0; always #4 ACLK=~ACLK;   // 125 MHz
  logic [7:0] AWID=0,BID,ARID=0,RID; logic [37:0] AWADDR=0,ARADDR=0; logic [7:0] AWLEN=0,ARLEN=0;
  logic AWVALID=0,AWREADY,WLAST=0,WVALID=0,WREADY,BVALID,BREADY=1,ARVALID=0,ARREADY,RLAST,RVALID,RREADY=1,irq;
  logic [63:0] WDATA=0,RDATA; logic [1:0] BRESP,RRESP;
  aes_gcm_soc_wrapper dut(.ACLK,.ARESETN,.AWID,.AWADDR,.AWLEN,.AWSIZE(3'd3),.AWBURST(2'd1),.AWVALID,.AWREADY,
    .WDATA,.WSTRB(8'hFF),.WLAST,.WVALID,.WREADY,.BID,.BRESP,.BVALID,.BREADY,.ARID,.ARADDR,.ARLEN,.ARSIZE(3'd3),
    .ARBURST(2'd1),.ARVALID,.ARREADY,.RID,.RDATA,.RRESP,.RLAST,.RVALID,.RREADY,.irq);
  int errs=0;
  // AXI write burst; inputs change at negedge, handshakes complete at posedge
  task automatic axi_wr(input [31:0] addr, input logic [63:0] q[], input int off, input int n, output logic [1:0] resp);
    @(negedge ACLK); AWADDR=addr; AWLEN=n-1; AWVALID=1; AWID=$urandom;
    #1 while(!AWREADY) begin @(negedge ACLK); #1; end
    @(negedge ACLK); AWVALID=0;
    for (int i=0;i<n;i++) begin
      while ($urandom%3==0) @(negedge ACLK);
      WDATA=q[off+i]; WLAST=(i==n-1); WVALID=1;
      #1 while(!WREADY) begin @(negedge ACLK); #1; end
      @(negedge ACLK); WVALID=0; WLAST=0;
    end
    #1 while(!BVALID) begin @(negedge ACLK); #1; end
    resp=BRESP; if (BID!==AWID) begin errs++; $display("  BID mismatch"); end
    @(negedge ACLK);
  endtask
  task automatic axi_rd(input [31:0] addr, input int n, ref logic [63:0] got[$], output logic [1:0] resp);
    @(negedge ACLK); ARADDR=addr; ARLEN=n-1; ARVALID=1; ARID=$urandom;
    #1 while(!ARREADY) begin @(negedge ACLK); #1; end
    @(negedge ACLK); ARVALID=0;
    for (int i=0;i<n;i++) begin
      RREADY=($urandom%3)!=0; #1
      while(!(RVALID&&RREADY)) begin @(negedge ACLK); RREADY=($urandom%3)!=0; #1; end
      got.push_back(RDATA); resp=RRESP;
      if (RLAST!==(i==n-1)) begin errs++; $display("  RLAST wrong at %0d",i); end
      if (RID!==ARID) begin errs++; $display("  RID mismatch"); end
      @(negedge ACLK);
    end
    RREADY=1;
  endtask
  task automatic wr32(input [31:0] a, input [31:0] d); logic [63:0] q[]; logic [1:0] r;
    q=new[1]; q[0]= a[2] ? {d,32'h0} : {32'h0,d}; axi_wr(a,q,0,1,r);
    if (r!=0) begin errs++; $display("  SLVERR write %h",a); end endtask
  task automatic rd32(input [31:0] a, output [31:0] d); logic [63:0] g[$]; logic [1:0] r;
    axi_rd(a,1,g,r); d=g[0][31:0]; if (r!=0) begin errs++; $display("  SLVERR read %h",a); end endtask
  task automatic drain(ref logic [63:0] got[$]); logic [31:0] st; logic [1:0] r; rd32(32'h04, st);
    if (st[20:16]!=0) axi_rd(32'h400, 2*st[20:16], got, r); endtask
  task automatic run_case(int id, logic [127:0] key, logic [95:0] iv, logic [127:0] tag, bit mode, bit bad,
                          logic [63:0] aad[], int na, logic [63:0] din[], logic [63:0] dout[], int nd);
    logic [63:0] got[$]; logic [31:0] st, t[4]; logic [1:0] r; int k;
    wr32(32'h00, {31'b0,mode} | 32'h10);
    wr32(32'h10,key[127:96]); wr32(32'h14,key[95:64]); wr32(32'h18,key[63:32]); wr32(32'h1C,key[31:0]);
    wr32(32'h20,iv[95:64]); wr32(32'h24,iv[63:32]); wr32(32'h28,iv[31:0]);
    if (mode) begin wr32(32'h30,tag[127:96]); wr32(32'h34,tag[95:64]); wr32(32'h38,tag[63:32]); wr32(32'h3C,tag[31:0]); end
    if (na>0) axi_wr(32'h500, aad, 0, 2*na, r);
    for (k=0; k<nd; k+=8) begin
      int nb = (nd-k>8) ? 8 : nd-k;
      axi_wr((k+nb==nd) ? 32'h700 : 32'h600, din, 2*k, 2*nb, r);
      drain(got);
    end
    repeat(40) @(negedge ACLK); drain(got);
    if (got.size()!=2*nd) begin errs++; $display("case%0d: got %0d beats want %0d",id,got.size(),2*nd); end
    for (int i=0;i<2*nd && i<got.size();i++) if (got[i]!==dout[i]) begin errs++; $display("case%0d beat%0d %h vs %h",id,i,got[i],dout[i]); break; end
    do rd32(32'h04, st); while (!(mode ? st[9] : st[8]));
    if (!mode) begin
      rd32(32'h40,t[0]); rd32(32'h44,t[1]); rd32(32'h48,t[2]); rd32(32'h4C,t[3]);
      if ({t[0],t[1],t[2],t[3]}!==tag) begin errs++; $display("case%0d tag %h want %h",id,{t[0],t[1],t[2],t[3]},tag); end
      else $display("case%0d enc %0d AAD + %0d PT blocks: data and tag OK",id,na,nd);
    end else if (st[10]!==!bad) begin errs++; $display("case%0d verify %b",id,st[10]); end
    else $display("case%0d dec: verify_pass=%b as expected",id,st[10]);
    rd32(32'h0C, st); if (!irq || st[0]!==1) begin errs++; $display("case%0d irq=%b stat=%h",id,irq,st); end
    @(negedge ACLK); if (dut.led[3]!==st[2] || dut.led[1]!==1 || dut.led[2]!==1) begin errs++; $display("case%0d led=%b",id,dut.led); end
    wr32(32'h0C, 32'h1F); repeat(4) @(negedge ACLK);
    if (irq) begin errs++; $display("case%0d irq not cleared",id); end
  endtask
  `include "tb_soc_vectors.svh"  // NIST TC3 + random vectors from Python cryptography (AESGCM)
  initial begin
    logic [63:0] g[$], q[]; logic [1:0] r; logic [31:0] st;
    repeat(4) @(negedge ACLK); ARESETN=1;
    axi_rd(32'h400, 4, g, r); if (g.size()!=4 || g[0]!==0) begin errs++; $display("empty read not zero"); end
    q=new[1]; q[0]=64'h1; axi_wr(32'h04, q, 0, 1, r);   // STATUS is read-only -> SLVERR
    if (r!==2'b10) begin errs++; $display("write to STATUS gave resp %b, want SLVERR", r); end
    case0(); case1(); case2(); case3(); case4();
    $display("DONE errs=%0d", errs); $finish;
  end
  initial begin #3000000 $display("TIMEOUT"); $finish; end
endmodule
