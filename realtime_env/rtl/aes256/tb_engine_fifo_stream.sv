//=============================================================================
// Testbench: tb_engine_fifo_stream.sv
// Directory: realtime_env/rtl/aes256/
// Description: Drives aes_gcm_engine with no serial link in front of it, the
//              way a parallel FIFO bridge (FX2LP slave FIFO, FT245) would:
//              one byte per clock while the RX FIFO has room, and a TX side
//              that takes each reply byte after TX_HOLD clocks. Measures the
//              ceiling of the engine itself. realtime_env/host/engine_ceiling.py
//              writes the stimulus and checks the answers.
//
// +stim=<file>: "<byte count> <expected reply bytes> <hex bytes>" on one line
// +out=<file>:  "<byte count> <hex bytes received>"
//=============================================================================

`timescale 1ns / 1ps

module tb_engine_fifo_stream #(
    parameter int KEY_BITS = 256,
    parameter int TX_HOLD  = 1      // Clocks tx_busy stays high per reply byte
);

    localparam int  CLK_FREQ_HZ = 50_000_000;
    localparam time CLK_PERIOD  = 20ns;
    localparam time REPLY_LIMIT = 200ms;

    logic       clk = 1'b0;
    logic       rst_n = 1'b0;
    logic [7:0] rx_data = '0;
    logic       rx_valid = 1'b0;
    logic       rx_overflow;
    logic [7:0] tx_data;
    logic       tx_start;
    logic       tx_busy = 1'b0;
    logic       led_busy, led_done;
    logic [4:0] led_unused;

    always #(CLK_PERIOD / 2) clk = ~clk;

    aes_gcm_engine #(.KEY_BITS(KEY_BITS), .CLK_FREQ_HZ(CLK_FREQ_HZ)) dut (.*);

    // TX side: a FIFO that accepts a byte and is ready again TX_HOLD clocks later
    logic [7:0] received[$];
    int         hold = 0;
    always @(posedge clk) begin
        if (tx_start) begin
            received.push_back(tx_data);
            tx_busy <= 1'b1;
            hold    <= TX_HOLD;
        end else if (hold > 1) begin
            hold <= hold - 1;
        end else begin
            tx_busy <= 1'b0;
            hold    <= 0;
        end
    end

    int overflows = 0;
    always @(posedge clk) if (rx_overflow) overflows++;

    initial begin
        string stim_path, out_path;
        int    stim, out, count, expected;
        logic [7:0] sent[];
        time   started, sent_ns;
        int    idx, stalls;

        if (!$value$plusargs("stim=%s", stim_path) || !$value$plusargs("out=%s", out_path))
            $fatal(1, "+stim and +out are required");
        stim = $fopen(stim_path, "r");
        out  = $fopen(out_path, "w");
        if (stim == 0 || out == 0) $fatal(1, "Cannot open the stimulus or the output file");
        if ($fscanf(stim, "%d %d", count, expected) != 2) $fatal(1, "Bad stimulus header");
        sent = new[count];
        for (int i = 0; i < count; i++)
            if ($fscanf(stim, "%x", sent[i]) != 1) $fatal(1, "Stimulus ends early");

        #(CLK_PERIOD * 10);
        @(posedge clk);
        rst_n <= 1'b1;
        #(CLK_PERIOD * 20);
        @(negedge clk);
        started = $time;
        idx = 0;
        stalls = 0;

        // One byte per clock while the RX FIFO has room (FX2LP: FLAG gates SLRD)
        while (idx < count) begin
            if (!dut.fifo_full) begin
                rx_data  = sent[idx];
                rx_valid = 1'b1;
                idx++;
            end else begin
                rx_valid = 1'b0;
                stalls++;
            end
            @(negedge clk);
        end
        rx_valid = 1'b0;
        sent_ns = $time - started;

        begin
            automatic time limit = $time + REPLY_LIMIT;
            while (received.size() < expected && $time < limit) @(negedge clk);
        end
        if (received.size() < expected)
            $fatal(1, "%0d of %0d reply bytes arrived", received.size(), expected);
        repeat (50) @(negedge clk);  // Catch anything extra

        $fwrite(out, "%0d", received.size());
        foreach (received[i]) $fwrite(out, " %02x", received[i]);
        $fwrite(out, "\n");
        $fclose(out);
        $fclose(stim);
        $display("ENGINE_DONE elapsed_ns=%0d sent_ns=%0d in_bytes=%0d out_bytes=%0d stalls=%0d overflows=%0d",
                 $time - started - 50 * CLK_PERIOD, sent_ns, count, received.size(), stalls, overflows);
        $finish;
    end

endmodule
