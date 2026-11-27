//=============================================================================
// Testbench: tb_core_latency.sv
// Directory: realtime_env/rtl/aes128/
// Description: Drives the AES-128-GCM core (RTL/AES_GCM.sv) directly, one
//              message after another, with the handshake of aes_gcm_engine.sv
//              (WRAP_START_KEY_IV .. WRAP_HOLD_PT_LAST), and counts the clocks
//              from the edge that takes load_IV to the first edge that sees
//              tag_valid. A "keep key" case pulses load_IV alone.
//              realtime_env/host/core_latency.py writes the stimulus and checks
//              every ciphertext and tag against the model.
//
// +stim=<file>: one case per line,
//   "<newkey 0|1> <AAD blocks> <data blocks> <key> <IV> <AAD blocks..> <data blocks..>" in hex
// +out=<file>:  one line per case, "<case> <clocks> <tag> <ciphertext>" in hex
//=============================================================================

`timescale 1ns / 1ps

module tb_core_latency;

    localparam time CLK_PERIOD = 20ns;
    localparam int  MAX_BLOCKS = 128;
    localparam int  TIMEOUT    = 10_000;  // Clocks to wait for the core to finish a message

    logic         clk = 1'b0;
    logic         rst_n = 1'b0;
    logic         load_key = 1'b0, load_IV = 1'b0;
    logic         load_AAD = 1'b0, no_AAD = 1'b0, AAD_last = 1'b0;
    logic         load_data = 1'b0, data_in_last = 1'b0;
    logic [127:0] cipher_key = '0, AAD = '0, data_in = '0;
    logic [95:0]  IV = '0;
    logic         tag_valid, verify_pass, CTR_counter_overflow;
    logic         data_valid, data_out_last, finish, tag_ref_ready;
    logic         key_ready, IV_ready, AAD_ready, data_ready, verify_done;
    logic [127:0] tag, data_out;

    always #(CLK_PERIOD / 2) clk = ~clk;

    AES_GCM dut (
        .clk(clk), .rst_n(rst_n), .load_key(load_key), .load_IV(load_IV),
        .mode(1'b0), .load_tag_ref(1'b0), .load_AAD(load_AAD), .no_AAD(no_AAD), .AAD_last(AAD_last),
        .load_data(load_data), .data_in_last(data_in_last), .verify_checked(1'b0),
        .cipher_key(cipher_key), .tag_ref(128'h0), .AAD(AAD), .data_in(data_in), .IV(IV),
        .tag_valid(tag_valid), .verify_pass(verify_pass), .CTR_counter_overflow(CTR_counter_overflow),
        .data_valid(data_valid), .data_out_last(data_out_last), .finish(finish),
        .tag_ref_ready(tag_ref_ready), .key_ready(key_ready), .IV_ready(IV_ready),
        .AAD_ready(AAD_ready), .data_ready(data_ready), .tag(tag), .data_out(data_out),
        .verify_done(verify_done)
    );

    //-------------------------------------------------------------------------
    // Monitor: clocks from the edge that takes load_IV to the first edge that
    // sees tag_valid, and data_out on every edge with data_valid
    //-------------------------------------------------------------------------
    logic [127:0] ct_mem [MAX_BLOCKS];
    int           ct_count;
    longint       cycle = 0, started = 0, clocks = 0;
    logic         tag_seen = 1'b0;
    logic [127:0] tag_got;

    always @(posedge clk) begin
        cycle++;
        if (load_IV) begin
            started  = cycle;
            ct_count = 0;
            tag_seen = 1'b0;
        end
        if (data_valid) begin
            if (ct_count < MAX_BLOCKS) ct_mem[ct_count] = data_out;
            ct_count++;
        end
        if (tag_valid && !tag_seen) begin
            clocks   = cycle - started;
            tag_got  = tag;
            tag_seen = 1'b1;
        end
    end

    //-------------------------------------------------------------------------
    // Driver: one clock edge of the engine FSM; every strobe drops unless set again
    //-------------------------------------------------------------------------
    task automatic tick();
        @(posedge clk);
        load_key     <= 1'b0;
        load_IV      <= 1'b0;
        load_AAD     <= 1'b0;
        no_AAD       <= 1'b0;
        AAD_last     <= 1'b0;
        load_data    <= 1'b0;
        data_in_last <= 1'b0;
    endtask

    logic [127:0] aad_mem [MAX_BLOCKS];
    logic [127:0] pt_mem  [MAX_BLOCKS];

    task automatic run_case(input logic newkey, input int n_aad, input int n_pt,
                            input logic [127:0] key, input logic [95:0] iv);
        int waited;
        // WRAP_IDLE: load the key and the IV together, or the IV alone to keep the key
        tick();
        cipher_key <= key;
        IV         <= iv;
        load_key   <= newkey;
        load_IV    <= 1'b1;
        tick();  // WRAP_START_KEY_IV

        // WRAP_WAIT_AAD_READY
        waited = 0;
        do begin
            tick();
            if (++waited > TIMEOUT) $fatal(1, "AAD_ready never rose");
        end while (!AAD_ready);
        if (n_aad == 0) begin
            no_AAD <= 1'b1;
        end else begin
            AAD      <= aad_mem[0];
            load_AAD <= 1'b1;
            if (n_aad == 1) begin
                AAD_last <= 1'b1;
                tick();  // WRAP_HOLD_AAD_LAST
                AAD_last <= 1'b1;
            end else begin
                for (int i = 1; i < n_aad; i++) begin
                    tick();  // WRAP_STREAM_AAD
                    AAD      <= aad_mem[i];
                    load_AAD <= 1'b1;
                    AAD_last <= (i == n_aad - 1);
                end
            end
        end

        // WRAP_WAIT_DATA_READY
        waited = 0;
        do begin
            tick();
            if (++waited > TIMEOUT) $fatal(1, "data_ready never rose");
        end while (!data_ready);
        data_in   <= pt_mem[0];
        load_data <= 1'b1;
        if (n_pt == 1) begin
            data_in_last <= 1'b1;
            tick();  // WRAP_HOLD_PT_LAST
            data_in_last <= 1'b1;
        end else begin
            for (int i = 1; i < n_pt; i++) begin
                tick();  // WRAP_STREAM_PT
                data_in      <= pt_mem[i];
                load_data    <= 1'b1;
                data_in_last <= (i == n_pt - 1);
            end
        end

        // Wait for finish, then one more clock before the next case
        waited = 0;
        do begin
            tick();
            if (++waited > TIMEOUT) $fatal(1, "finish never rose");
        end while (!finish);
        tick();
    endtask

    initial begin
        string        stim_path, out_path;
        int           stim, out, cases;
        int           newkey, n_aad, n_pt;
        logic [127:0] key;
        logic [95:0]  iv;

        if (!$value$plusargs("stim=%s", stim_path) || !$value$plusargs("out=%s", out_path))
            $fatal(1, "+stim and +out are required");
        stim = $fopen(stim_path, "r");
        out  = $fopen(out_path, "w");
        if (stim == 0 || out == 0) $fatal(1, "Cannot open the stimulus or the output file");

        repeat (5) @(posedge clk);
        rst_n <= 1'b1;

        cases = 0;
        while ($fscanf(stim, "%d %d %d %h %h", newkey, n_aad, n_pt, key, iv) == 5) begin
            if (n_aad > MAX_BLOCKS || n_pt < 1 || n_pt > MAX_BLOCKS)
                $fatal(1, "Case %0d: %0d AAD and %0d data blocks do not fit", cases, n_aad, n_pt);
            for (int i = 0; i < n_aad; i++)
                if ($fscanf(stim, "%h", aad_mem[i]) != 1) $fatal(1, "Case %0d: AAD ends early", cases);
            for (int i = 0; i < n_pt; i++)
                if ($fscanf(stim, "%h", pt_mem[i]) != 1) $fatal(1, "Case %0d: data ends early", cases);

            run_case(newkey != 0, n_aad, n_pt, key, iv);
            if (!tag_seen) $fatal(1, "Case %0d: finish came without tag_valid", cases);
            if (ct_count != n_pt) $fatal(1, "Case %0d: %0d of %0d data blocks came out", cases, ct_count, n_pt);

            $fwrite(out, "%0d %0d %032h ", cases, clocks, tag_got);
            for (int i = 0; i < n_pt; i++) $fwrite(out, "%032h", ct_mem[i]);
            $fwrite(out, "\n");
            $display("CORE_LAT case=%0d newkey=%0d aad=%0d blocks=%0d clocks=%0d",
                     cases, newkey != 0, n_aad, n_pt, clocks);
            cases++;
        end

        $fclose(out);
        $fclose(stim);
        $display("CORE_LAT_DONE cases=%0d", cases);
        $finish;
    end

endmodule
