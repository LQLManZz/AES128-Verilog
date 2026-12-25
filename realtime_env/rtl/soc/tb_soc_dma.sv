// Self-checking TB of aes_gcm_soc_wrapper_dma (Verilator 5: verilator --binary --timing --top-module tb_soc_dma ...).
// Each case runs as a DMA would: one stream of writes (AAD then payload) and, at the same time,
// one stream of reads, in random burst lengths, with 64-bit or 32-bit beats.
`timescale 1ns/1ps
module tb_soc_dma;
  logic ACLK=0, ARESETN=0; always #4 ACLK=~ACLK;   // 125 MHz
  logic [7:0] AWID=0,BID,ARID=0,RID; logic [37:0] AWADDR=0,ARADDR=0; logic [7:0] AWLEN=0,ARLEN=0;
  logic [2:0] AWSIZE=3, ARSIZE=3; logic [7:0] WSTRB=8'hFF;
  logic AWVALID=0,AWREADY,WLAST=0,WVALID=0,WREADY,BVALID,BREADY=1,ARVALID=0,ARREADY,RLAST,RVALID,RREADY=1,irq;
  logic [63:0] WDATA=0,RDATA; logic [1:0] BRESP,RRESP; logic [3:0] led;
  aes_gcm_soc_wrapper_dma #(.TIMEOUT(300)) dut(.ACLK,.ARESETN,.AWID,.AWADDR,.AWLEN,.AWSIZE,.AWBURST(2'd1),.AWVALID,.AWREADY,
    .WDATA,.WSTRB,.WLAST,.WVALID,.WREADY,.BID,.BRESP,.BVALID,.BREADY,.ARID,.ARADDR,.ARLEN,.ARSIZE,
    .ARBURST(2'd1),.ARVALID,.ARREADY,.RID,.RDATA,.RRESP,.RLAST,.RVALID,.RREADY,.irq,.led);
  int errs=0;
  int narrow=0;  // 1: 32-bit beats
  int seq=0;     // 1: all writes, then all reads (a CPU with one message that fits the FIFO)
  int regburst=0; // 1: key and IV as one 32-bit-beat burst each (as a DMA would write them)

  // One write burst of n beats of 2^size bytes from a little-endian word stream, starting at beat index `first`
  task automatic axi_wr(input [37:0] addr, input logic [31:0] beats[$], input int first, input int n, input int size,
                        output logic [1:0] resp);
    @(negedge ACLK); AWADDR=addr; AWLEN=n-1; AWSIZE=size; AWVALID=1;
    #1 while(!AWREADY) begin @(negedge ACLK); #1; end
    @(negedge ACLK); AWVALID=0;
    for (int i=0;i<n;i++) begin
      while ($urandom%4==0) @(negedge ACLK);
      if (size==3) begin WDATA={beats[first+2*i+1], beats[first+2*i]}; WSTRB=8'hFF; end
      else begin   // 32-bit beat on the lane its address picks
        logic upper = (addr[2] ^ i[0]);
        WDATA = upper ? {beats[first+i], 32'h0} : {32'h0, beats[first+i]}; WSTRB = upper ? 8'hF0 : 8'h0F;
      end
      WLAST=(i==n-1); WVALID=1;
      #1 while(!WREADY) begin @(negedge ACLK); #1; end
      @(negedge ACLK); WVALID=0; WLAST=0;
    end
    #1 while(!BVALID) begin @(negedge ACLK); #1; end
    resp=BRESP; @(negedge ACLK);
  endtask
  task automatic axi_rd(input [37:0] addr, input int n, input int size, ref logic [31:0] got[$], output logic [1:0] resp);
    @(negedge ACLK); ARADDR=addr; ARLEN=n-1; ARSIZE=size; ARVALID=1;
    #1 while(!ARREADY) begin @(negedge ACLK); #1; end
    @(negedge ACLK); ARVALID=0;
    resp=0;
    for (int i=0;i<n;i++) begin
      RREADY=($urandom%3)!=0; #1
      while(!(RVALID&&RREADY)) begin @(negedge ACLK); RREADY=($urandom%3)!=0; #1; end
      if (size==3) begin got.push_back(RDATA[31:0]); got.push_back(RDATA[63:32]); end
      else got.push_back((addr[2] ^ i[0]) ? RDATA[63:32] : RDATA[31:0]);
      resp |= RRESP;
      if (RLAST!==(i==n-1)) begin errs++; $display("  RLAST wrong at %0d",i); end
      @(negedge ACLK);
    end
    RREADY=1;
  endtask
  task automatic wr32(input [37:0] a, input [31:0] d); logic [31:0] q[$]; logic [1:0] r;
    q.push_back(d); axi_wr(a, q, 0, 1, 2, r); if (r!=0) begin errs++; $display("  SLVERR write %h",a); end endtask
  task automatic rd32(input [37:0] a, output [31:0] d); logic [31:0] g[$]; logic [1:0] r;
    axi_rd(a, 1, 2, g, r); d=g[0]; if (r!=0) begin errs++; $display("  SLVERR read %h",a); end endtask

  // Same signature as tb_soc.sv so tb_soc_vectors.svh can be reused: 64-bit little-endian words
  task automatic run_case(int id, logic [127:0] key, logic [95:0] iv, logic [127:0] tag, bit mode, bit bad,
                          logic [63:0] aad[], int na, logic [63:0] din[], logic [63:0] dout[], int nd);
    logic [31:0] in[$], got[$], st, t[4]; int per = narrow ? 1 : 2, total, done, k, outw;
    logic [1:0] r;
    for (int i=0;i<2*na;i++) begin in.push_back(aad[i][31:0]); in.push_back(aad[i][63:32]); end
    for (int i=0;i<2*nd;i++) begin in.push_back(din[i][31:0]); in.push_back(din[i][63:32]); end
    wr32(38'h00, {31'b0,mode} | 32'h10);
    if (regburst) begin
      logic [31:0] q[$]; logic [1:0] r;
      // a 64-bit-beat burst on the key first: only one lane a beat lands, but the bus must not hang
      q = '{32'hdead0000, 32'hbeef0000, 32'h1, 32'h2}; axi_wr(38'h10, q, 0, 2, 3, r);
      if (r!=0) begin errs++; $display("case%0d 64-bit reg burst resp %b",id,r); end
      q = '{key[127:96], key[95:64], key[63:32], key[31:0]}; axi_wr(38'h10, q, 0, 4, 2, r);
      q = '{iv[95:64], iv[63:32], iv[31:0]};                axi_wr(38'h20, q, 0, 3, 2, r);
    end else begin
      wr32(38'h10,key[127:96]); wr32(38'h14,key[95:64]); wr32(38'h18,key[63:32]); wr32(38'h1C,key[31:0]);
      wr32(38'h20,iv[95:64]); wr32(38'h24,iv[63:32]); wr32(38'h28,iv[31:0]);
    end
    if (mode) begin wr32(38'h30,tag[127:96]); wr32(38'h34,tag[95:64]); wr32(38'h38,tag[63:32]); wr32(38'h3C,tag[31:0]); end
    wr32(38'h800, na); wr32(38'h804, nd);
    total = in.size();      // 32-bit words in
    outw  = 4*nd;           // 32-bit words out
    if (seq) begin
      k=0; while (k<total) begin int n = 1+$urandom%16; if (n>(total-k)/per) n=(total-k)/per;
        axi_wr(38'h40000 + 4*k, in, k, n, narrow ? 2 : 3, r); if (r!=0) begin errs++; $display("case%0d write SLVERR",id); end
        k+=n*per; end
      done=0; while (done<outw) begin int n = 1+$urandom%16; if (n>(outw-done)/per) n=(outw-done)/per;
        axi_rd(38'h80000 + 4*done, n, narrow ? 2 : 3, got, r); if (r!=0) begin errs++; $display("case%0d read SLVERR",id); end
        done+=n*per; end
    end else fork
      begin k=0; while (k<total) begin int n = 1+$urandom%16; if (n>(total-k)/per) n=(total-k)/per;
        axi_wr(38'h40000 + 4*k, in, k, n, narrow ? 2 : 3, r); if (r!=0) begin errs++; $display("case%0d write SLVERR",id); end
        k+=n*per; end end
      begin done=0; while (done<outw) begin int n = 1+$urandom%16; if (n>(outw-done)/per) n=(outw-done)/per;
        axi_rd(38'h80000 + 4*done, n, narrow ? 2 : 3, got, r); if (r!=0) begin errs++; $display("case%0d read SLVERR",id); end
        done+=n*per; end end
    join
    begin  // over-read as the PDMA does (to the next 64 B): zero at once, no error
      logic [31:0] extra[$]; logic [1:0] r; time t0 = $time; int ov = (16 - (outw % 16)) % 16;
      if (ov) begin
        axi_rd(38'h80000 + 4*outw, ov, 2, extra, r);
        foreach (extra[i]) if (extra[i]!==0) begin errs++; $display("case%0d over-read %h",id,extra[i]); break; end
        if ($time - t0 > 200*8) begin errs++; $display("case%0d over-read waited %0t",id,$time-t0); end
      end
    end
    for (int i=0;i<2*nd;i++) if ({got[2*i+1],got[2*i]}!==dout[i]) begin errs++; $display("case%0d word%0d %h vs %h",id,i,{got[2*i+1],got[2*i]},dout[i]); break; end
    do rd32(38'h04, st); while (!(mode ? st[9] : st[8]));
    if (!mode) begin
      rd32(38'h40,t[0]); rd32(38'h44,t[1]); rd32(38'h48,t[2]); rd32(38'h4C,t[3]);
      if ({t[0],t[1],t[2],t[3]}!==tag) begin errs++; $display("case%0d tag %h want %h",id,{t[0],t[1],t[2],t[3]},tag); end
      else $display("case%0d enc %0d AAD + %0d PT blocks, %0d-bit beats: data and tag OK",id,na,nd,narrow?32:64);
    end else if (st[10]!==!bad) begin errs++; $display("case%0d verify %b",id,st[10]); end
    else $display("case%0d dec, %0d-bit beats: verify_pass=%b as expected",id,narrow?32:64,st[10]);
    rd32(38'h0C, st); if (!irq || st[0]!==1) begin errs++; $display("case%0d irq=%b stat=%h",id,irq,st); end
    rd32(38'h808, st); if (st!==0) begin errs++; $display("case%0d ERRORS=%h",id,st); end
    wr32(38'h0C, 32'h1F);
  endtask
  `include "tb_soc_vectors.svh"
  initial begin
    logic [31:0] g[$], st; logic [1:0] r;
    repeat(4) @(negedge ACLK); ARESETN=1;
    case0(); case1(); case2(); case3(); case4();
    narrow=1; case0(); case2(); case4();
    seq=1; $display("-- sequential"); case1(); case3(); narrow=0; case0(); case4();
    seq=0; regburst=1; $display("-- key/IV by burst"); case0(); case2(); case4();
    // Reading with nothing to come: OKAY and zero after TIMEOUT (no bus error, see the window header), flagged
    wr32(38'h800, 0); wr32(38'h804, 1);   // a message whose input never comes
    axi_rd(38'h80000, 2, 3, g, r); if (r!==2'b00 || g[0]!==0) begin errs++; $display("empty read resp %b data %h", r, g[0]); end
    rd32(38'h808, st); if (st[1]!==1) begin errs++; $display("read timeout not flagged %h", st); end
    rd32(38'h828, st); if (st[7:0]!==1 || st[10:8]!==3 || st[31:16]!==16'h8000) begin errs++; $display("AR info %h", st); end
    rd32(38'h830, st); if (st[15:0]==0 || st[31:16]==0) begin errs++; $display("AR/AW counts %h", st); end
    $display("DONE errs=%0d", errs); $finish;
  end
  initial begin #20000000 $display("TIMEOUT"); $finish; end
endmodule
